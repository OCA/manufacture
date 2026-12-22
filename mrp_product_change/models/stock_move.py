# Copyright 2026 Tecnativa - Carlos Dauden
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from odoo import models


class StockMove(models.Model):
    _inherit = "stock.move"

    def _adjust_procure_method(self, picking_type_code=False):
        # The stock to change is already in hand: a make to order rule of
        # the product would procure it again
        if self.env.context.get("mrp_product_change"):
            return
        return super()._adjust_procure_method(picking_type_code=picking_type_code)
