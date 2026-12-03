# Copyright 2024 Quartile
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests.common import TransactionCase


class TestMrpMtoOwner(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mto_route = cls.env.ref("stock.route_warehouse0_mto")
        manufacture_route = cls.env.ref("mrp.route_warehouse0_manufacture")
        if not mto_route.active:
            mto_route.write({"active": True})
        cls.product1 = cls.env["product.product"].create(
            {
                "name": "Product 1",
                "type": "product",
                "route_ids": [(6, 0, [mto_route.id, manufacture_route.id])],
            }
        )
        cls.product2 = cls.env["product.product"].create(
            {
                "name": "Product 2",
                "type": "product",
                "route_ids": [(6, 0, [mto_route.id, manufacture_route.id])],
            }
        )
        cls.product3 = cls.env["product.product"].create(
            {"name": "Product 3", "type": "product"}
        )
        # Create BOMs for each product
        cls.bom1 = cls.env["mrp.bom"].create(
            {
                "product_id": cls.product1.id,
                "product_tmpl_id": cls.product1.product_tmpl_id.id,
                "bom_line_ids": [
                    (0, 0, {"product_id": cls.product2.id, "product_qty": 1})
                ],
            }
        )
        cls.bom2 = cls.env["mrp.bom"].create(
            {
                "product_id": cls.product2.id,
                "product_tmpl_id": cls.product2.product_tmpl_id.id,
                "bom_line_ids": [
                    (0, 0, {"product_id": cls.product3.id, "product_qty": 1})
                ],
            }
        )

    def _assert_child_mo_owner(self):
        owner = self.env["res.partner"].search([], limit=1)
        mo = self.env["mrp.production"].create(
            {
                "product_id": self.product1.id,
                "product_qty": 1,
                "bom_id": self.bom1.id,
                "product_uom_id": self.product1.uom_id.id,
                "owner_id": owner.id,
            }
        )
        # Confirm MO to trigger child MO creation
        mo.action_confirm()
        # Find the child MO for the second product
        child_mo = mo._get_children()
        # Test if the owner_id of MO and child MO are the same
        self.assertEqual(mo.owner_id, owner)
        self.assertEqual(mo.owner_id, child_mo.owner_id, "Owner IDs do not match")

    def test_mo_owner_id(self):
        self._assert_child_mo_owner()

    def test_mo_owner_id_pbm(self):
        # The child MO's destination is the pick-components move, not a raw move.
        self.env.ref("stock.warehouse0").manufacture_steps = "pbm"
        self._assert_child_mo_owner()

    def test_mo_owner_id_pbm_sam(self):
        self.env.ref("stock.warehouse0").manufacture_steps = "pbm_sam"
        self._assert_child_mo_owner()
