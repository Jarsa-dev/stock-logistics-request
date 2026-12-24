# Copyright 2026 Jarsa (https://www.jarsa.com)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).

from odoo import models


class StockMove(models.Model):
    _inherit = "stock.move"

    def _merge_moves_fields(self):
        """The merge links the allocations to the first move. Do it beforehand
        with sudo, as purchase users cannot write on allocations and increasing
        a confirmed purchase line merges the new move into the open one."""
        if self.purchase_line_id:
            self.sudo().allocation_ids.stock_move_id = self[0]
        return super()._merge_moves_fields()

    def _clean_merged(self):
        """Decreasing a confirmed purchase line takes the quantity from the open
        moves. Fit their allocations before the emptied moves are cancelled, as
        that also closes the requests without anything left to receive."""
        res = super()._clean_merged()
        # sudo: purchase users cannot write on allocations
        for line in self.sudo().purchase_line_id:
            line._fit_stock_request_allocations(self)
        return res
