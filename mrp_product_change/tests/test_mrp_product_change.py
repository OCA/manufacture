# Copyright 2026 Tecnativa - Carlos Dauden
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form

from odoo.addons.base.tests.common import BaseCommon


class TestMrpProductChange(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.groups_id += cls.env.ref("stock.group_production_lot")
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        cls.stock_location = cls.warehouse.lot_stock_id
        category = cls.env["product.category"].create(
            {"name": "Phones", "property_cost_method": "average"}
        )
        product_vals = {
            "is_storable": True,
            "tracking": "serial",
            "categ_id": category.id,
        }
        cls.phone = cls.env["product.product"].create(
            dict(product_vals, name="Phone", standard_price=400)
        )
        cls.refurbished = cls.env["product.product"].create(
            dict(product_vals, name="Refurbished phone", standard_price=100)
        )
        cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": cls.refurbished.product_tmpl_id.id,
                "bom_line_ids": [
                    Command.create(
                        {
                            "product_id": cls.env["product.product"]
                            .create({"name": "Box"})
                            .id
                        }
                    )
                ],
            }
        )
        # Received first, so the removal strategy would take it
        cls.other_lot = cls._add_stock(cls.phone, "SN-OTHER")
        cls.lot = cls._add_stock(cls.phone, "SN-OLD")
        cls._add_stock(cls.refurbished, "SN-REF")

    @classmethod
    def _add_stock(cls, product, lot_name):
        lot = cls.env["stock.lot"].create({"name": lot_name, "product_id": product.id})
        cls.env["stock.quant"].create(
            {
                "product_id": product.id,
                "location_id": cls.stock_location.id,
                "lot_id": lot.id,
                "inventory_quantity": 1,
            }
        ).action_apply_inventory()
        return lot

    def _get_quant(self, lot):
        return lot.quant_ids.filtered(
            lambda quant: quant.location_id == self.stock_location
        )

    def _apply(self, wizard):
        action = wizard.action_apply()
        return self.env["mrp.production"].browse(action["res_id"])

    def test_change_serial_number_of_a_repaired_unit(self):
        wizard_form = Form(
            self.env["mrp.product.change"].with_context(
                active_model="stock.lot", active_ids=self.lot.ids
            )
        )
        self.assertEqual(wizard_form.quant_id, self._get_quant(self.lot))
        self.assertEqual(wizard_form.new_product_id, self.phone)
        self.assertFalse(wizard_form.new_lot_name)
        wizard_form.new_lot_name = "SN-NEW"
        production = self._apply(wizard_form.save())
        self.assertEqual(production.state, "done")
        new_lot = production.lot_producing_id
        self.assertEqual((new_lot.name, new_lot.product_id), ("SN-NEW", self.phone))
        self.assertEqual(self.lot.product_qty, 0)
        self.assertEqual(self.other_lot.product_qty, 1)
        self.assertEqual(new_lot.product_qty, 1)
        finished_line = production.move_finished_ids.move_line_ids
        self.assertEqual(finished_line.consume_line_ids.lot_id, self.lot)
        self.assertEqual(finished_line.move_id.stock_valuation_layer_ids.value, 400)

    def test_change_product_keeping_serial_number(self):
        wizard = (
            self.env["mrp.product.change"]
            .with_context(
                active_model="stock.quant", active_ids=self._get_quant(self.lot).ids
            )
            .create({})
        )
        wizard.new_product_id = self.refurbished
        self.assertEqual(wizard.new_lot_name, "SN-OLD")
        wizard.extra_cost = 25
        production = self._apply(wizard)
        self.assertEqual(production.move_raw_ids.product_id, self.phone)
        new_lot = production.lot_producing_id
        self.assertEqual(
            (new_lot.name, new_lot.product_id), ("SN-OLD", self.refurbished)
        )
        self.assertEqual(new_lot.product_qty, 1)
        self.assertEqual(self.lot.product_qty, 0)
        self.assertEqual(
            production.move_finished_ids.stock_valuation_layer_ids.value, 425
        )

    def test_change_stock_out_of_any_warehouse(self):
        returns = self.env["stock.location"].create({"name": "Returns"})
        self.assertFalse(returns.warehouse_id)
        self._get_quant(self.lot).move_quants(returns)
        wizard = (
            self.env["mrp.product.change"]
            .with_context(active_model="stock.lot", active_ids=self.lot.ids)
            .create({"new_product_id": self.refurbished.id})
        )
        self.assertEqual(wizard.location_id, returns)
        self.assertEqual(wizard.picking_type_id, self.warehouse.manu_type_id)
        production = self._apply(wizard)
        self.assertEqual(production.state, "done")
        self.assertEqual(
            production.lot_producing_id.quant_ids.filtered(
                lambda quant: quant.quantity > 0
            ).location_id,
            self.warehouse.manu_type_id.default_location_dest_id,
        )

    def test_nothing_to_change(self):
        wizard = self.env["mrp.product.change"].create(
            {"quant_id": self._get_quant(self.lot).id, "new_lot_name": "SN-OLD"}
        )
        with self.assertRaisesRegex(UserError, "SN-OLD would not change"):
            wizard.action_apply()

    def test_new_serial_number_already_in_stock(self):
        wizard = self.env["mrp.product.change"].create(
            {"quant_id": self._get_quant(self.lot).id, "new_lot_name": "SN-OTHER"}
        )
        with self.assertRaisesRegex(UserError, "SN-OTHER of Phone is already in stock"):
            wizard.action_apply()
        self.assertEqual(self.lot.product_qty, 1)

    def test_stock_offered(self):
        wizard_form = Form(
            self.env["mrp.product.change"].with_context(
                active_model="stock.lot", active_ids=self.lot.ids
            )
        )
        self.assertEqual(
            self.env["stock.quant"].search(wizard_form.quant_id_domain),
            self._get_quant(self.lot),
        )

    def test_serial_number_reserved_elsewhere(self):
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.warehouse.out_type_id.id,
                "location_id": self.stock_location.id,
                "location_dest_id": self.env.ref("stock.stock_location_customers").id,
                "move_ids": [
                    Command.create(
                        {
                            "name": self.phone.name,
                            "product_id": self.phone.id,
                            "product_uom_qty": 1,
                            "location_id": self.stock_location.id,
                            "location_dest_id": self.env.ref(
                                "stock.stock_location_customers"
                            ).id,
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        picking.move_ids._do_unreserve()
        picking.move_ids._update_reserved_quantity(
            1, self.stock_location, lot_id=self.lot
        )
        wizard = self.env["mrp.product.change"].create(
            {
                "quant_id": self._get_quant(self.lot).id,
                "quantity": 1,
                "new_lot_name": "SN-NEW",
            }
        )
        with self.assertRaisesRegex(UserError, "Only 0.0 Units of Phone SN-OLD"):
            wizard.action_apply()

    def test_change_part_of_a_lot_with_make_to_order_route(self):
        mto_route = self.env.ref("stock.route_warehouse0_mto")
        mto_route.active = True
        product = self.env["product.product"].create(
            {
                "name": "Cable",
                "is_storable": True,
                "tracking": "lot",
                "route_ids": [Command.link(mto_route.id)],
            }
        )
        lot = self.env["stock.lot"].create({"name": "LOT-A", "product_id": product.id})
        self.env["stock.quant"].create(
            {
                "product_id": product.id,
                "location_id": self.stock_location.id,
                "lot_id": lot.id,
                "inventory_quantity": 5,
            }
        ).action_apply_inventory()
        wizard = self.env["mrp.product.change"].create(
            {
                "quant_id": self._get_quant(lot).id,
                "quantity": 2,
                "new_lot_name": "LOT-B",
            }
        )
        production = self._apply(wizard)
        self.assertEqual(production.state, "done")
        self.assertEqual(lot.product_qty, 3)
        self.assertEqual(production.lot_producing_id.product_qty, 2)
