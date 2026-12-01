# Copyright 2022 Camptocamp SA
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl)

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import Form

from odoo.addons.base.tests.common import BaseCommon


class TestManufacturingOrderAutoValidate(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Configure the WH to manufacture in at least two steps to get a
        # "pick components" transfer operation
        cls.wh = cls.env.ref("stock.warehouse0")
        cls.wh.manufacture_steps = "pbm"
        cls.uom_unit = cls.env.ref("uom.product_uom_unit")
        # Configure the product to be replenished through manufacture route
        cls.manufacture_route = cls.env.ref("mrp.route_warehouse0_manufacture")
        cls.product_template = cls.env["product.template"].create(
            {
                "name": "Table Top",
                "is_storable": True,
                "tracking": "serial",
                "uom_id": cls.uom_unit.id,
                "route_ids": [Command.set(cls.manufacture_route.ids)],
            }
        )
        cls.component = cls.env["product.product"].create(
            {
                "name": "Wood Panel",
                "is_storable": True,
                "uom_id": cls.uom_unit.id,
            }
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.component, cls.wh.lot_stock_id, 50
        )
        # Configure the BoM to auto-validate manufacturing orders
        # NOTE: to ease tests we take a BoM with only one component
        cls.bom = cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": cls.product_template.id,
                "product_uom_id": cls.uom_unit.id,
                "product_qty": 1,
                "mo_auto_validation": True,
                "bom_line_ids": [
                    Command.create(
                        {
                            "product_id": cls.component.id,
                            "product_qty": 2,
                            "product_uom_id": cls.uom_unit.id,
                        }
                    )
                ],
            }
        )

    @classmethod
    def _replenish_product(cls, product, product_qty=1, product_uom=None):
        if product_uom is None:
            product_uom = cls.uom_unit
        wiz = (
            cls.env["product.replenish"]
            .with_context(default_product_id=product.id)
            .create(
                {
                    "quantity": product_qty,
                    "product_uom_id": product_uom.id,
                }
            )
        )
        wiz.launch_replenishment()

    @classmethod
    def _create_manufacturing_order(cls, bom, product_qty=1):
        with Form(cls.env["mrp.production"]) as form:
            form.bom_id = bom
            form.product_qty = product_qty
            order = form.save()
            order.invalidate_model()
            return order

    @classmethod
    def _validate_picking(cls, picking, moves=None):
        """Validate a stock transfer.

        `moves` can be set with a list of tuples [(move, quantity)] to
        process the transfer partially.
        """
        if moves is None:
            moves = []
        for move in picking.move_ids:
            # Try to match a move to set a given qty
            for move2, qty_done in moves:
                if move == move2:
                    move.quantity = qty_done
                    break
            else:
                move.quantity = move.product_uom_qty
            move.picked = True
        picking._action_done()

    def test_get_manufacturing_orders_pbm(self):
        """Get the MO from transfers in a 2 steps configuration."""
        # WH already configured as 'Pick components and then manufacture (2 steps)'
        order = self._create_manufacturing_order(self.bom)
        order.action_confirm()
        picking_pick = order.picking_ids
        self.assertEqual(picking_pick._get_manufacturing_orders(), order)

    def test_get_manufacturing_orders_pbm_sam(self):
        """Get the MO from transfers in a 3 steps configuration."""
        self.wh.manufacture_steps = "pbm_sam"
        order = self._create_manufacturing_order(self.bom)
        order.action_confirm()
        picking_pick = order.picking_ids.filtered(
            lambda o: "Pick" in o.picking_type_id.name
        )
        self.assertEqual(picking_pick._get_manufacturing_orders(), order)
        picking_pick.action_assign()
        self._validate_picking(picking_pick)
        picking_store = order.picking_ids.filtered(
            lambda o: "Store" in o.picking_type_id.name
        )
        self.assertFalse(picking_store._get_manufacturing_orders())

    def test_create_order_too_much_qty_to_produce(self):
        """Creation of MO for 2 finished product while BoM produces 1."""
        with self.assertRaisesRegex(ValidationError, r"is restricted to"):
            self._create_manufacturing_order(self.bom, product_qty=2)

    def test_auto_validate_disabled(self):
        """Auto-validation of MO disabled. No change in the standard behavior."""
        self.bom.mo_auto_validation = False
        order = self._create_manufacturing_order(self.bom)
        order.action_confirm()
        self.assertEqual(order.state, "confirmed")
        picking = order.picking_ids
        picking.action_assign()
        self.assertEqual(picking.state, "assigned")
        self._validate_picking(picking)
        self.assertEqual(picking.state, "done")
        self.assertEqual(order.state, "confirmed")

    def test_auto_validate_one_qty_to_produce(self):
        """Auto-validation of MO with components for 1 finished product."""
        order = self._create_manufacturing_order(self.bom)
        order.action_confirm()
        self.assertEqual(order.state, "confirmed")
        picking = order.picking_ids
        picking.action_assign()
        self.assertEqual(picking.state, "assigned")
        self._validate_picking(picking)
        self.assertEqual(picking.state, "done")
        self.assertEqual(order.state, "done")
        self.assertTrue(order.lot_producing_ids)

    def test_auto_validate_two_qty_to_produce(self):
        """Auto-validation of MO with components for 2 finished product."""
        self.bom.product_qty = 2
        order = self._create_manufacturing_order(self.bom, product_qty=2)
        order.action_confirm()
        self.assertEqual(order.state, "confirmed")
        picking = order.picking_ids
        picking.action_assign()
        self.assertEqual(picking.state, "assigned")
        self._validate_picking(picking)
        self.assertEqual(picking.state, "done")
        self.assertEqual(order.state, "done")
        self.assertTrue(order.lot_producing_ids)

    def test_auto_validate_with_not_enough_components(self):
        """MO not validated: not enough components to produce 1 finished product."""
        self.bom.product_qty = 2
        self.bom.bom_line_ids.product_qty = 4
        order = self._create_manufacturing_order(self.bom, product_qty=2)
        order.action_confirm()
        self.assertEqual(order.state, "confirmed")
        # Process 'Pick components' with not enough qties to process at least
        # 1 finished product (2 components required but only 1 transfered)
        picking = order.picking_ids
        picking.action_assign()
        self.assertEqual(picking.state, "assigned")
        self._validate_picking(picking, moves=[(picking.move_ids, 1)])
        self.assertEqual(picking.state, "done")
        self.assertEqual(picking.backorder_ids.move_ids.product_uom_qty, 3)
        # Check that no MO gets validated in the process
        order_done = picking._get_manufacturing_orders(states=("done",))
        self.assertFalse(order_done)
        self.assertEqual(order.state, "confirmed")
        self.assertEqual(order.product_qty, 2)

    def test_keep_qty_on_replenishment(self):
        existing_mos = self.env["mrp.production"].search([])
        self._replenish_product(self.product_template.product_variant_id, product_qty=1)
        created_mos = self.env["mrp.production"].search(
            [("id", "not in", existing_mos.ids)]
        )
        self.assertEqual(len(created_mos), 1)
        self.assertEqual(created_mos.product_qty, self.bom.product_qty)
        self.assertFalse(any("split" in m.body for m in created_mos.message_ids))
        self.assertFalse(any("increased" in m.body for m in created_mos.message_ids))

    def test_split_qty_on_replenishment(self):
        existing_mos = self.env["mrp.production"].search([])
        self._replenish_product(self.product_template.product_variant_id, product_qty=3)
        created_mos = self.env["mrp.production"].search(
            [("id", "not in", existing_mos.ids)]
        )
        self.assertEqual(len(created_mos), 3)
        for mo in created_mos:
            self.assertEqual(mo.product_qty, self.bom.product_qty)
            self.assertTrue(any("split" in m.body for m in mo.message_ids))

    def test_raise_qty_on_replenishment(self):
        existing_mos = self.env["mrp.production"].search([])
        self.bom.product_qty = 5
        self._replenish_product(self.product_template.product_variant_id, product_qty=3)
        created_mos = self.env["mrp.production"].search(
            [("id", "not in", existing_mos.ids)]
        )
        self.assertEqual(len(created_mos), 1)
        self.assertEqual(created_mos.product_qty, self.bom.product_qty)
        self.assertTrue(any("increased" in m.body for m in created_mos.message_ids))

    def test_double_procurement_same_group(self):
        """Check multiple procurements with same references.

        When running multiple procurements with the same references the system
        will try to add to existing procurements (cf. `_run_manufacture`)
        The check on auto validate will not allow that.
        A new mo should be created.
        """
        existing_mos = self.env["mrp.production"].search([])
        self.bom.product_qty = 1
        self._replenish_product(self.product_template.product_variant_id, product_qty=1)
        created_mos_1 = self.env["mrp.production"].search(
            [("id", "not in", existing_mos.ids)]
        )
        self.assertTrue(created_mos_1)
        self.env["stock.rule"].run(
            [
                self.env["stock.rule"].Procurement(
                    self.product_template.product_variant_id,
                    1,
                    self.uom_unit,
                    self.wh.lot_stock_id,
                    "Manual Replenishment",
                    "Manual Replenishment",
                    self.wh.company_id,
                    {
                        "warehouse_id": self.wh,
                        "route_ids": self.manufacture_route,
                        "date_planned": fields.Datetime.now(),
                        "reference_ids": created_mos_1.reference_ids,
                    },
                )
            ]
        )
        created_mos_2 = self.env["mrp.production"].search(
            [("id", "not in", (existing_mos | created_mos_1).ids)]
        )
        self.assertTrue(created_mos_1 != created_mos_2)

    def test_onchange_type(self):
        bom = self.env["mrp.bom"].new(
            {
                "product_tmpl_id": self.product_template.id,
                "type": "normal",
                "mo_auto_validation": True,
            }
        )
        bom.onchange_type_auto_validation()
        self.assertTrue(bom.mo_auto_validation)
        bom.type = "phantom"
        bom.onchange_type_auto_validation()
        self.assertFalse(bom.mo_auto_validation)

    def test_order_without_bom(self):
        order = self.env["mrp.production"].create(
            {"product_id": self.component.id, "product_qty": 3}
        )
        self.assertFalse(order.bom_id)
        self.assertFalse(order.auto_validate)

    def test_replenishment_without_auto_validation(self):
        """Quantities are not adapted when the BoM is not auto-validated."""
        self.bom.mo_auto_validation = False
        existing_mos = self.env["mrp.production"].search([])
        self._replenish_product(self.product_template.product_variant_id, product_qty=3)
        created_mos = self.env["mrp.production"].search(
            [("id", "not in", existing_mos.ids)]
        )
        self.assertEqual(len(created_mos), 1)
        self.assertEqual(created_mos.product_qty, 3)

    def test_adapt_values_qty_for_auto_validation(self):
        uom_dozen = self.env.ref("uom.product_uom_dozen")
        bom_no_auto = self.bom.copy({"mo_auto_validation": False})
        values_list = [
            {"product_id": self.component.id, "product_qty": 2.0},
            {
                "bom_id": bom_no_auto.id,
                "product_qty": 2.0,
                "product_uom_id": self.uom_unit.id,
            },
            {
                "bom_id": self.bom.id,
                "product_qty": 1.0,
                "product_uom_id": uom_dozen.id,
            },
        ]
        production = self.env["mrp.production"].with_context(
            _split_create_values_for_auto_validation=True
        )
        new_values_list, messages = production.adapt_values_qty_for_auto_validation(
            values_list
        )
        # values without BoM or with a BoM not auto-validated are kept as is
        self.assertEqual(new_values_list[:2], values_list[:2])
        # 1 dozen is split into 12 orders of 1 unit, the quantity of the BoM
        self.assertEqual(len(new_values_list), 14)
        for values in new_values_list[2:]:
            self.assertEqual(values["product_qty"], 1)
            self.assertEqual(values["product_uom_id"], self.uom_unit.id)
        self.assertEqual(sorted(messages), list(range(2, 14)))

    def test_handle_mark_done_result(self):
        order = self._create_manufacturing_order(self.bom)
        # an action opening the backorder: nothing left to do
        self.assertTrue(order.handle_mark_done_result({"res_model": "mrp.production"}))
        with self.assertLogs(
            "odoo.addons.mrp_production_auto_validate.models.mrp_production",
            level="WARNING",
        ) as logs:
            self.assertTrue(order.handle_mark_done_result({"res_model": "res.partner"}))
        self.assertIn("'res.partner' wizard is not supported", logs.output[0])

    def test_auto_validate_backorder(self):
        """The backorder wizard bypasses the quantity restriction of the BoM."""
        self.product_template.tracking = "none"
        self.bom.product_qty = 2
        order = self._create_manufacturing_order(self.bom, product_qty=2)
        order.action_confirm()
        with Form(order) as form:
            form.qty_producing = 1
        action = order.button_mark_done()
        self.assertEqual(action["res_model"], "mrp.production.backorder")
        order.handle_mark_done_result(action)
        self.assertEqual(order.state, "done")
        self.assertEqual(order.qty_produced, 1)
        backorder = self.env["mrp.production"].search(
            [
                ("product_id", "=", order.product_id.id),
                ("id", "!=", order.id),
            ]
        )
        self.assertEqual(backorder.product_qty, 1)

    def test_auto_validate_skip_immediate(self):
        """The 'skip_immediate' key of the transfer is not given to the MO."""
        order = self._create_manufacturing_order(self.bom)
        order.action_confirm()
        picking = order.picking_ids
        picking.action_assign()
        self._validate_picking(picking.with_context(skip_immediate=True))
        self.assertEqual(picking.state, "done")
        self.assertEqual(order.state, "done")

    def test_validate_picking_without_order(self):
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.wh.in_type_id.id,
                "location_id": self.env.ref("stock.stock_location_suppliers").id,
                "location_dest_id": self.wh.lot_stock_id.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": self.component.id,
                            "product_uom_qty": 1,
                            "location_id": self.env.ref(
                                "stock.stock_location_suppliers"
                            ).id,
                            "location_dest_id": self.wh.lot_stock_id.id,
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        self.assertFalse(picking._get_manufacturing_orders())
        self._validate_picking(picking)
        self.assertEqual(picking.state, "done")

    def test_backorder_wizard(self):
        """A backorder created from the wizard keeps its own quantity."""
        self.product_template.tracking = "none"
        self.bom.product_qty = 2
        order = self._create_manufacturing_order(self.bom, product_qty=2)
        order.action_confirm()
        with Form(order) as form:
            form.qty_producing = 1
        action = order.button_mark_done()
        wiz = Form(
            self.env["mrp.production.backorder"].with_context(**action["context"])
        ).save()
        wiz.action_backorder()
        # what happens at the end of the request
        self.env.flush_all()
        self.assertEqual(order.state, "done")
        backorder = self.env["mrp.production"].search(
            [
                ("product_id", "=", order.product_id.id),
                ("id", "!=", order.id),
            ]
        )
        self.assertEqual(backorder.product_qty, 1)
        self.assertEqual(backorder.state, "confirmed")
