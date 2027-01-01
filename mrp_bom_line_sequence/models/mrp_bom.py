# Copyright 2019-20 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo import models


class MrpBom(models.Model):
    _inherit = "mrp.bom"

    def _reset_sequence(self):
        for rec in self:
            for sequence, line in enumerate(
                rec.bom_line_ids.sorted(
                    lambda bom_line: (bom_line.sequence, bom_line.id)
                ),
                start=1,
            ):
                if line.sequence != sequence:
                    line.sequence = sequence

    def copy(self, default=None):
        new_boms = super(MrpBom, self.with_context(keep_line_sequence=True)).copy(
            default
        )
        # Do not leak the context to the lines added later to the copy
        return new_boms.with_env(self.env)
