# Copyright 2020 Jarsa Sistemas, S.A. de C.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models


class StockRequestOrder(models.Model):
    _inherit = "stock.request.order"

    partner_id = fields.Many2one(
        "res.partner",
    )
    # Kept apart from reference_ids, which is copied when duplicating the order
    procurement_reference_id = fields.Many2one(
        "stock.reference",
        copy=False,
        readonly=True,
        help="Reference created on confirmation to group in a single transfer the "
        "requests of an order with partner and without references.",
    )

    @api.onchange("partner_id")
    def _onchange_partner_id(self):
        if self.partner_id:
            self.stock_request_ids.update(
                {
                    "partner_id": self.partner_id,
                }
            )

    def _get_procurement_reference(self):
        """Return the reference shared by all the requests of the order"""
        self.ensure_one()
        if not self.procurement_reference_id:
            self.procurement_reference_id = self.env["stock.reference"].create(
                {"name": self.name}
            )
        return self.procurement_reference_id
