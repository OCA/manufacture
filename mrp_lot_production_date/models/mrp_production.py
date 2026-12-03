# Copyright 2023 Camptocamp SA
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl)

from odoo import fields, models


class MrpProduction(models.Model):
    _inherit = "mrp.production"

    def _post_inventory(self, cancel_backorder=False):
        res = super()._post_inventory(cancel_backorder=cancel_backorder)
        lots = self.lot_producing_ids.filtered(lambda lot: not lot.production_date)
        if lots:
            lots.write({"production_date": fields.Datetime.now()})
        return res
