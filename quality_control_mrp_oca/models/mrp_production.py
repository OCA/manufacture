# Copyright 2014 Serv. Tec. Avanzados - Pedro M. Baeza
# Copyright 2018 Simone Rubino - Agile Business Group
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models

from odoo.addons.quality_control_oca.models.qc_trigger_line import _filter_trigger_lines


class MrpProduction(models.Model):
    _inherit = "mrp.production"

    @api.depends("qc_inspections_ids")
    def _compute_created_inspections(self):
        for production in self:
            production.created_inspections = len(production.qc_inspections_ids)

    qc_inspections_ids = fields.One2many(
        comodel_name="qc.inspection",
        inverse_name="production_id",
        copy=False,
        string="Inspections",
        help="Inspections related to this production.",
    )
    created_inspections = fields.Integer(
        compute="_compute_created_inspections", string="Created inspections"
    )

    def _get_qc_trigger_lines(self, product, timings):
        qc_trigger = self.env.ref("quality_control_mrp_oca.qc_trigger_mrp")
        trigger_lines = set()
        for model in [
            "qc.trigger.product_category_line",
            "qc.trigger.product_template_line",
            "qc.trigger.product_line",
        ]:
            trigger_lines = trigger_lines.union(
                self.env[model].get_trigger_line_for_product(
                    qc_trigger, timings, product
                )
            )
        return _filter_trigger_lines(trigger_lines)

    def action_confirm(self):
        draft_productions = self.filtered(lambda p: p.state == "draft")
        res = super().action_confirm()
        inspection_model = self.env["qc.inspection"].sudo()
        for move in draft_productions.move_finished_ids:
            for trigger_line in self._get_qc_trigger_lines(
                move.product_id, ["before", "plan_ahead"]
            ):
                inspection_model._make_inspection(move, trigger_line, date=move.date)
        return res

    def action_cancel(self):
        res = super().action_cancel()
        self.sudo().qc_inspections_ids.filtered(
            lambda x: x.state == "plan"
        ).action_cancel()
        return res

    def _post_inventory(self, cancel_backorder=False):
        done_moves = self.mapped("move_finished_ids").filtered(
            lambda r: r.state == "done"
        )
        res = super()._post_inventory(cancel_backorder=cancel_backorder)
        inspection_model = self.env["qc.inspection"]
        new_done_moves = (
            self.mapped("move_finished_ids").filtered(lambda r: r.state == "done")
            - done_moves
        )
        plan_inspections = (
            inspection_model.sudo()
            ._get_existing_inspections(new_done_moves)
            .filtered(lambda x: x.state == "plan")
        )
        plan_inspections.write({"state": "ready", "date": fields.Datetime.now()})
        for move in new_done_moves:
            planned_tests = plan_inspections.filtered(
                lambda i, move=move: i.object_id == move
            ).test
            for trigger_line in self._get_qc_trigger_lines(move.product_id, ["after"]):
                if trigger_line.test in planned_tests:
                    # The plan ahead inspection already covers this trigger line
                    continue
                inspection_model._make_inspection(move, trigger_line)
        return res
