# Copyright 2015 Oihane Crucelaegui - AvanzOSC
# Copyright 2018 Simone Rubino - Agile Business Group
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.fields import Command
from odoo.tests import Form

from odoo.addons.quality_control_oca.tests.test_quality_control import (
    TestQualityControlOcaBase,
)


class TestQualityControlMrp(TestQualityControlOcaBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.trigger = cls.env.ref("quality_control_mrp_oca.qc_trigger_mrp")
        # Materials
        product_form = Form(cls.env["product.product"])
        product_form.name = "Part 1 Product"
        cls.mat1 = product_form.save()
        product_form = Form(cls.env["product.product"])
        product_form.name = "Part 2 Product"
        cls.mat2 = product_form.save()
        # Bom
        bom_form = Form(cls.env["mrp.bom"])
        bom_form.product_tmpl_id = cls.product.product_tmpl_id
        bom_form.product_qty = 1.0
        bom_form.type = "normal"
        with bom_form.bom_line_ids.new() as material_form:
            material_form.product_id = cls.mat1
            material_form.product_qty = 1
        with bom_form.bom_line_ids.new() as material_form:
            material_form.product_id = cls.mat2
            material_form.product_qty = 1
        cls.bom = bom_form.save()
        # Production
        production_form = Form(cls.env["mrp.production"])
        production_form.product_id = cls.product.product_variant_id
        production_form.bom_id = cls.bom
        production_form.product_qty = 2.0
        cls.production1 = production_form.save()
        cls.production1.action_confirm()
        cls.production1.action_assign()
        # Inspection
        inspection_lines = cls.inspection_model._prepare_inspection_lines(cls.test)
        cls.inspection1 = cls.inspection_model.create(
            {"name": "Test Inspection", "inspection_lines": inspection_lines}
        )

    def test_inspection_create_for_product(self):
        self.product.product_variant_id.qc_triggers = [
            Command.create({"trigger": self.trigger.id, "test": self.test.id})
        ]
        self.production1.qty_producing = self.production1.product_qty
        self.production1._post_inventory()
        self.assertEqual(
            self.production1.created_inspections,
            1,
            "Only one inspection must be created",
        )

        self.product.qc_triggers = [
            Command.create({"trigger": self.trigger.id, "test": self.test.id})
        ]
        self.production1.qty_producing = self.production1.product_qty
        self.production1._post_inventory()
        self.assertEqual(
            self.production1.created_inspections,
            1,
            "Only one inspection must be created",
        )

    def test_inspection_create_for_category(self):
        self.product.categ_id.qc_triggers = [
            Command.create({"trigger": self.trigger.id, "test": self.test.id})
        ]
        self.production1.qty_producing = self.production1.product_qty
        self.production1._post_inventory()
        self.assertEqual(
            self.production1.created_inspections,
            1,
            "Only one inspection must be created",
        )

    def test_inspection_create_only_one(self):
        self.product.qc_triggers = [
            Command.create({"trigger": self.trigger.id, "test": self.test.id})
        ]
        self.product.categ_id.qc_triggers = [
            Command.create({"trigger": self.trigger.id, "test": self.test.id})
        ]
        self.production1.qty_producing = self.production1.product_qty
        self.production1._post_inventory()
        self.assertEqual(
            self.production1.created_inspections,
            1,
            "Only one inspection must be created",
        )

    def test_inspection_with_partial_fabrication(self):
        self.product.qc_triggers = [
            Command.create({"trigger": self.trigger.id, "test": self.test.id})
        ]
        self.production1.qty_producing = 1.0
        self.production1._post_inventory()
        self.assertEqual(
            self.production1.created_inspections,
            1,
            "Only one inspection must be created.",
        )
        self.production1.qty_producing = self.production1.product_qty
        self.production1._post_inventory()
        self.assertEqual(
            self.production1.created_inspections, 2, "There must be only 2 inspections."
        )

    def test_qc_inspection_mo(self):
        self.inspection1.write(
            {"object_id": f"{self.production1._name},{self.production1.id}"}
        )
        self.assertEqual(self.inspection1.production_id, self.production1)

    def _create_production_with_triggers(self, trigger_lines_vals):
        """Create a production of the product with the given QC trigger lines.

        :param trigger_lines_vals: list of (test, timing) tuples
        """
        self.product.qc_triggers = [
            Command.create(
                {"trigger": self.trigger.id, "test": test.id, "timing": timing}
            )
            for test, timing in trigger_lines_vals
        ]
        production_form = Form(self.env["mrp.production"])
        production_form.product_id = self.product
        production_form.bom_id = self.bom
        production_form.product_qty = 2.0
        return production_form.save()

    def _produce(self, production):
        with Form(production) as production_form:
            production_form.qty_producing = 2.0
        production.button_mark_done()
        self.assertEqual(production.state, "done")

    def test_inspection_before_and_after_timing(self):
        """A product with a 'before' and an 'after' control must get one
        inspection when the production is confirmed and another one when it
        is produced."""
        test_after = self.test.copy({"name": "Generic Test (after)"})
        production = self._create_production_with_triggers(
            [(self.test, "before"), (test_after, "after")]
        )
        # Confirming the production creates only the 'before' inspection
        production.action_confirm()
        self.assertEqual(production.created_inspections, 1)
        inspection_before = production.qc_inspections_ids
        self.assertEqual(inspection_before.test, self.test)
        self.assertEqual(inspection_before.state, "ready")
        self.assertEqual(inspection_before.qty, 2.0)
        # Producing creates the 'after' inspection
        self._produce(production)
        self.assertEqual(production.created_inspections, 2)
        inspection_after = production.qc_inspections_ids - inspection_before
        self.assertEqual(inspection_after.test, test_after)
        self.assertEqual(inspection_after.state, "ready")
        self.assertEqual(inspection_after.qty, 2.0)

    def test_inspection_plan_ahead_and_after_timing_same_test(self):
        """The plan ahead inspection already covers an 'after' control with the
        same test, so no other inspection is created when producing."""
        production = self._create_production_with_triggers(
            [(self.test, "plan_ahead"), (self.test, "after")]
        )
        production.action_confirm()
        self.assertEqual(production.created_inspections, 1)
        inspection = production.qc_inspections_ids
        self.assertEqual(inspection.state, "plan")
        self._produce(production)
        self.assertEqual(production.created_inspections, 1)
        self.assertEqual(production.qc_inspections_ids, inspection)
        self.assertEqual(inspection.state, "ready")

    def test_inspection_plan_ahead_and_after_timing_different_test(self):
        """A plan ahead inspection does not prevent the creation of an 'after'
        inspection with a different test."""
        test_after = self.test.copy({"name": "Generic Test (after)"})
        production = self._create_production_with_triggers(
            [(self.test, "plan_ahead"), (test_after, "after")]
        )
        production.action_confirm()
        self.assertEqual(production.created_inspections, 1)
        inspection_plan = production.qc_inspections_ids
        self.assertEqual(inspection_plan.state, "plan")
        self._produce(production)
        self.assertEqual(production.created_inspections, 2)
        self.assertEqual(inspection_plan.state, "ready")
        inspection_after = production.qc_inspections_ids - inspection_plan
        self.assertEqual(inspection_after.test, test_after)
        self.assertEqual(inspection_after.state, "ready")

    def test_inspection_plan_ahead_cancel(self):
        """Cancelling the production cancels its plan ahead inspections."""
        production = self._create_production_with_triggers([(self.test, "plan_ahead")])
        production.action_confirm()
        inspection = production.qc_inspections_ids
        self.assertEqual(inspection.state, "plan")
        production.action_cancel()
        self.assertEqual(inspection.state, "canceled")
