# Copyright 2017-18 ForgeFlow S.L.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo import Command
from odoo.tests.common import TransactionCase


class MrpProductionCase(TransactionCase):
    def setUp(self, *args, **kwargs):
        super().setUp(*args, **kwargs)

        self.warehouse = self.env["stock.warehouse"].create(
            {
                "name": "X Warehouse",
                "code": "X WH",
                "reception_steps": "one_step",
                "delivery_steps": "ship_only",
            }
        )

        self.category = self.env["product.category"].create({"name": "Test"})

        self.loc_stock = self.warehouse.lot_stock_id
        self.bin_loc_stock = self.env["stock.location"].create(
            {"name": "Bin 1", "location_id": self.loc_stock.id, "usage": "internal"}
        )

        self.product1 = self.env["product.product"].create(
            {
                "name": "Desk",
                "is_storable": True,
                "categ_id": self.category.id,
            }
        )
        self.component = self.env["product.product"].create(
            {"name": "Desk Component", "is_storable": True}
        )
        self.bom1 = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": self.product1.product_tmpl_id.id,
                "product_qty": 1,
                "bom_line_ids": [
                    Command.create({"product_id": self.component.id, "product_qty": 1})
                ],
            }
        )

        self.putaway_strategy = self.env["stock.putaway.rule"].create(
            {
                "product_id": self.product1.id,
                "location_in_id": self.loc_stock.id,
                "location_out_id": self.bin_loc_stock.id,
            }
        )
        self.loc_stock.putaway_rule_ids = self.putaway_strategy

    def _create_mo(
        self,
        product=False,
        bom=False,
        src_loc=False,
        dest_loc=False,
        qty=10.0,
        uom=False,
    ):
        if not product:
            product = self.product1
        uom = product.uom_id or uom
        if not bom:
            bom = self.bom1
        if not src_loc:
            src_loc = self.loc_stock
        if not dest_loc:
            dest_loc = self.loc_stock
        res = {
            "product_id": product.id,
            "bom_id": bom.id,
            "location_src_id": src_loc.id,
            "location_dest_id": dest_loc.id,
            "product_qty": qty,
            "product_uom_id": uom.id,
        }
        return self.env["mrp.production"].create(res)

    def test_putaway_strategy_01(self):
        """Tests if the putaway strategy applies to a Manufacturing Order."""
        # Create MO
        mo = self._create_mo()
        for finished in mo.move_finished_ids:
            self.assertEqual(
                finished.location_dest_id,
                self.bin_loc_stock,
                "Putaway strategy hasn't been applied.",
            )
        self.assertEqual(mo.location_dest_id, self.bin_loc_stock)
        self.assertTrue(
            mo.message_ids.filtered(lambda m: "Applied Putaway strategy" in str(m.body))
        )

    def test_putaway_strategy_02_no_rule(self):
        """Without a putaway rule for the product, the destination is kept."""
        product2 = self.env["product.product"].create(
            {"name": "Chair", "is_storable": True}
        )
        bom2 = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": product2.product_tmpl_id.id,
                "product_qty": 1,
                "bom_line_ids": [
                    Command.create({"product_id": self.component.id, "product_qty": 1})
                ],
            }
        )
        mo = self._create_mo(
            product=product2,
            bom=bom2,
            src_loc=self.loc_stock,
            dest_loc=self.loc_stock,
        )
        self.assertEqual(mo.location_dest_id, self.loc_stock)
        self.assertEqual(mo.move_finished_ids.location_dest_id, self.loc_stock)
        self.assertFalse(
            mo.message_ids.filtered(lambda m: "Applied Putaway strategy" in str(m.body))
        )
