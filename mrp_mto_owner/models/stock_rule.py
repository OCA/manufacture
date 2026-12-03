# Copyright 2024 Quartile
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class StockRule(models.Model):
    _inherit = "stock.rule"

    def _prepare_mo_vals(
        self,
        product_id,
        product_qty,
        product_uom,
        location_dest_id,
        name,
        origin,
        company_id,
        values,
        bom,
    ):
        vals = super(StockRule, self)._prepare_mo_vals(
            product_id,
            product_qty,
            product_uom,
            location_dest_id,
            name,
            origin,
            company_id,
            values,
            bom,
        )
        move_dest_ids = values.get("move_dest_ids")
        if move_dest_ids:
            # In 2/3-step manufacturing the parent's raw move is behind a pick move.
            dest_moves = self.env["stock.move"].browse(
                move_dest_ids._rollup_move_dests(set(move_dest_ids.ids))
            )
            owner = dest_moves.raw_material_production_id.owner_id[:1]
            if owner:
                vals["owner_id"] = owner.id
        return vals
