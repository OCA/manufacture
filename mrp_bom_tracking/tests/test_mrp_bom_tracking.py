# Copyright 2019 ForgeFlow S.L. (https://www.forgeflow.com)
# - Lois Rilo <lois.rilo@forgeflow.com>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo.tests.common import TransactionCase


class TestBomTracking(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.product_obj = cls.env["product.product"]
        cls.bom_obj = cls.env["mrp.bom"]
        cls.bom_line_obj = cls.env["mrp.bom.line"]

        # Create products:
        cls.product_1 = cls.product_obj.create({"name": "TEST 01", "type": "product"})
        cls.component_1 = cls.product_obj.create({"name": "RM 01", "type": "product"})
        cls.component_2 = cls.product_obj.create({"name": "RM 02", "type": "product"})
        # cls.uom_1 = cls.env['uom.uom'].create({"name": "RM UOM", "category_id": 1})
        cls.component_2_alt = cls.product_obj.create(
            {"name": "RM 02-B", "type": "product"}
        )

        # Create Bills of Materials:
        cls.bom = cls.bom_obj.create(
            {"product_tmpl_id": cls.product_1.product_tmpl_id.id}
        )
        cls.line_1 = cls.bom_line_obj.create(
            {"product_id": cls.component_1.id, "bom_id": cls.bom.id, "product_qty": 2.0}
        )
        cls.line_2 = cls.bom_line_obj.create(
            {"product_id": cls.component_2.id, "bom_id": cls.bom.id, "product_qty": 5.0}
        )

    def test_01_change_bom_lines(self):
        self.component_3 = self.product_obj.create({"name": "RM 03", "type": "product"})
        bom_line_ids = self.bom_line_obj.create(
            {
                "product_id": self.component_3.id,
                "product_qty": 2.0,
                "bom_id": self.bom.id,
            }
        )
        self.bom.write({"bom_line_ids": [(6, 0, bom_line_ids.ids)]})

    def test_01_change_bom_line_qty(self):
        before = self.bom.message_ids
        self.line_2.write({"product_qty": 3.0})
        after = self.bom.message_ids
        self.assertEqual(len(after - before), 1)

    def test_02_change_bom_line_product(self):
        before = self.bom.message_ids
        self.line_2.write({"product_id": self.component_2_alt.id})
        after = self.bom.message_ids
        self.assertEqual(len(after - before), 1)
        self.line_2.write({"product_uom_id": 2})

    def test_03_change_bom_line_qty_rounding(self):
        self.line_2.write({"product_qty": 2})
        before = self.bom.message_ids
        self.line_2.write({"product_qty": 2.0000000000001})
        after = self.bom.message_ids
        self.assertEqual(len(after - before), 0)

    def test_04_change_bom_line_qty_to_zero(self):
        before = self.bom.message_ids
        self.line_2.write({"product_qty": 0.0})
        after = self.bom.message_ids
        self.assertEqual(len(after - before), 1)
        self.assertIn(self.component_2.name, after[0].body)
        self.assertIn("0.0", after[0].body)

    def test_05_delete_bom_line(self):
        before = self.bom.message_ids
        self.bom.write({"bom_line_ids": [(2, self.line_2.id)]})
        after = self.bom.message_ids
        self.assertEqual(len(after - before), 1)
        self.assertIn(self.component_2.name, after[0].body)

    def test_06_unlink_bom_line_command(self):
        before = self.bom.message_ids
        self.bom.write({"bom_line_ids": [(3, self.line_2.id)]})
        after = self.bom.message_ids
        self.assertEqual(len(after - before), 1)
        self.assertIn(self.component_2.name, after[0].body)

    def test_07_unlink_bom_line(self):
        before = self.bom.message_ids
        self.line_2.unlink()
        after = self.bom.message_ids
        self.assertEqual(len(after - before), 1)
        self.assertIn(self.component_2.name, after[0].body)

    def test_08_replace_bom_lines(self):
        before = self.bom.message_ids
        self.bom.write({"bom_line_ids": [(6, 0, self.line_1.ids)]})
        after = self.bom.message_ids
        self.assertEqual(len(after - before), 1)
        self.assertIn(self.component_2.name, after[0].body)
        self.assertNotIn(self.component_1.name, after[0].body)

    def test_09_delete_bom_lines_on_multiple_boms(self):
        product_2 = self.product_obj.create({"name": "TEST 02", "type": "product"})
        component_3 = self.product_obj.create({"name": "RM 03", "type": "product"})
        bom_2 = self.bom_obj.create({"product_tmpl_id": product_2.product_tmpl_id.id})
        line_3 = self.bom_line_obj.create(
            {"product_id": component_3.id, "bom_id": bom_2.id, "product_qty": 4.0}
        )
        before_1 = self.bom.message_ids
        before_2 = bom_2.message_ids
        (self.bom | bom_2).write(
            {"bom_line_ids": [(2, self.line_2.id), (2, line_3.id)]}
        )
        after_1 = self.bom.message_ids
        after_2 = bom_2.message_ids
        self.assertEqual(len(after_1 - before_1), 1)
        self.assertEqual(len(after_2 - before_2), 1)
        self.assertIn(self.component_2.name, after_1[0].body)
        self.assertNotIn(component_3.name, after_1[0].body)
        self.assertIn(component_3.name, after_2[0].body)
        self.assertNotIn(self.component_2.name, after_2[0].body)

    def test_10_write_unchanged_qty_and_uom(self):
        before = self.bom.message_ids
        self.line_2.write(
            {
                "product_qty": self.line_2.product_qty,
                "product_uom_id": self.line_2.product_uom_id.id,
            }
        )
        after = self.bom.message_ids
        self.assertEqual(len(after - before), 0)

    def test_11_change_bom_line_uom(self):
        dozen = self.env.ref("uom.product_uom_dozen")
        before = self.bom.message_ids
        self.line_2.write({"product_uom_id": dozen.id})
        after = self.bom.message_ids
        self.assertEqual(len(after - before), 1)
        self.assertIn(dozen.display_name, after[0].body)
