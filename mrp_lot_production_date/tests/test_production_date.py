# Copyright 2023 Camptocamp SA
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl)

from datetime import datetime

from odoo import Command
from odoo.tests import Form

from odoo.addons.base.tests.common import BaseCommon


class TestMrpLotProductionDate(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.component = cls.env["product.product"].create(
            {"name": "Component", "type": "consu"}
        )
        cls.product_lot = cls._create_product_with_bom("lot")
        cls.product_serial = cls._create_product_with_bom("serial")

    @classmethod
    def _create_product_with_bom(cls, tracking):
        product = cls.env["product.product"].create(
            {
                "name": f"Finished product ({tracking})",
                "type": "consu",
                "is_storable": True,
                "tracking": tracking,
            }
        )
        cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": product.product_tmpl_id.id,
                "product_qty": 1,
                "bom_line_ids": [
                    Command.create({"product_id": cls.component.id, "product_qty": 1})
                ],
            }
        )
        return product

    @classmethod
    def _create_manufacturing_order(cls, product, product_qty=1):
        with Form(cls.env["mrp.production"]) as form:
            form.product_id = product
            form.product_qty = product_qty
            order = form.save()
            order.action_confirm()
        return order

    def test_lot_production_date(self):
        order = self._create_manufacturing_order(self.product_lot, product_qty=3)
        order.action_generate_serial()
        order.button_mark_done()
        self.assertEqual(order.state, "done")
        self.assertTrue(order.lot_producing_ids.production_date)

    def test_serial_production_date_multiple_serials(self):
        order = self._create_manufacturing_order(self.product_serial, product_qty=2)
        order.lot_producing_ids = [
            Command.create({"product_id": self.product_serial.id, "name": name})
            for name in ("SN-1", "SN-2")
        ]
        order.qty_producing = 2
        order.set_qty_producing()
        order.button_mark_done()
        self.assertEqual(order.state, "done")
        self.assertEqual(len(order.lot_producing_ids), 2)
        self.assertTrue(all(order.lot_producing_ids.mapped("production_date")))

    def test_existing_production_date_is_kept(self):
        order = self._create_manufacturing_order(self.product_lot)
        order.action_generate_serial()
        production_date = datetime(2026, 1, 15, 8, 0)
        order.lot_producing_ids.production_date = production_date
        order.button_mark_done()
        self.assertEqual(order.lot_producing_ids.production_date, production_date)
