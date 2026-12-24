# Copyright 2017-20 ForgeFlow S.L. (https://www.forgeflow.com)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    stock_request_ids = fields.Many2many(
        comodel_name="stock.request", string="Stock Requests", copy=False
    )

    def unlink(self):
        """
        Cancel the stock.request
        related to the purchase order line
        because it does not occur automatically
        and causes inconsistency by keeping the SR state as 'In Progress' (open).
        """
        # sudo: purchase users cannot cancel requests, and those that are also
        # requesters cannot read the requests of other users
        stock_request_to_cancel = self.sudo().stock_request_ids
        res = super().unlink()
        if stock_request_to_cancel:
            stock_request_to_cancel.action_cancel()
        return res

    def _create_stock_moves(self, picking=False):
        moves = super()._create_stock_moves(picking)
        # sudo: purchase users cannot create allocations, and those that are
        # also requesters cannot read the requests of other users
        new_moves = moves.sudo().filtered(
            lambda m: m.uom_id.compare(m.product_uom_qty, 0.0) > 0
        )
        for line in new_moves.purchase_line_id:
            line._allocate_stock_requests(
                new_moves.filtered(lambda m, line=line: m.purchase_line_id == line)
            )
        # The constraint ran on the creation of the moves, before allocating
        moves._check_company_stock_request()
        return moves

    def _get_stock_request_allocated_qty(self, requests):
        """Quantity of the requests received or to receive with these lines, in
        the product UoM. Cancelled moves and vendor returns do not count."""
        allocations = self._get_outgoing_incoming_moves()[1].allocation_ids
        return sum(
            alloc.allocated_product_qty + alloc.open_product_qty
            for alloc in allocations
            if alloc.stock_request_id in requests
        )

    def _create_stock_request_allocation(self, request, move, product_qty):
        return self.env["stock.request.allocation"].create(
            {
                "stock_request_id": request.id,
                "stock_move_id": move.id,
                "requested_product_uom_qty": self.product_id.uom_id._compute_quantity(
                    product_qty, request.product_uom_id, round=False
                ),
            }
        )

    def _allocate_stock_requests(self, moves):
        """Share out the quantity of the new moves among the requests, the
        oldest first, up to what each one has pending to allocate."""
        self.ensure_one()
        requests = self.stock_request_ids.sorted("id")
        if not requests:
            return
        product_uom = self.product_id.uom_id
        pending_qtys = {
            request: max(
                request.product_qty
                - request.purchase_line_ids._get_stock_request_allocated_qty(request),
                0.0,
            )
            for request in requests
        }
        # Increasing a confirmed line that was fully allocated: the last request
        # takes the surplus
        previous_qty = self.env.context.get("previous_product_qty", {}).get(self.id)
        allocated_qty = self._get_stock_request_allocated_qty(requests)
        if (
            previous_qty is not None
            and product_uom.compare(allocated_qty, previous_qty) >= 0
        ):
            surplus_qty = (
                self.product_uom_qty - allocated_qty - sum(pending_qtys.values())
            )
            pending_qtys[requests[-1]] += max(surplus_qty, 0.0)
        for move in moves:
            move_qty = move.product_qty
            for request in requests:
                qty = min(pending_qtys[request], move_qty)
                # A request without any quantity is still linked to the move, to
                # be closed with it
                if product_uom.is_zero(qty) and request.allocation_ids:
                    continue
                pending_qtys[request] -= qty
                move_qty -= qty
                self._create_stock_request_allocation(request, move, qty)

    def _fit_stock_request_allocations(self, merged_moves):
        """Fit the open allocations in the quantity left in the open moves after
        decreasing the line. The oldest requests keep their quantity, in other
        open moves if needed. Then leave one allocation per request and move. An
        empty one is only kept if the request has no other, to be closed with the
        move."""
        self.ensure_one()
        product_uom = self.product_id.uom_id
        open_moves = self._get_outgoing_incoming_moves()[1].filtered(
            lambda m: m.state != "done"
        )
        # The quantity of the merged moves is already in the remaining ones
        free_qtys = {
            move: 0.0 if move in merged_moves else max(move.product_qty, 0.0)
            for move in open_moves
        }
        remaining_moves = open_moves.filtered(
            lambda m: product_uom.compare(free_qtys[m], 0.0) > 0
        )
        for alloc in open_moves.allocation_ids.sorted(
            lambda a: (a.stock_request_id.id, a.id)
        ):
            request = alloc.stock_request_id
            pending_qty = alloc.open_product_qty
            for move in alloc.stock_move_id | open_moves:
                qty = min(pending_qty, free_qtys[move])
                if move == alloc.stock_move_id:
                    if product_uom.compare(qty, pending_qty) < 0:
                        alloc.requested_product_uom_qty = product_uom._compute_quantity(
                            alloc.allocated_product_qty + qty,
                            request.product_uom_id,
                            round=False,
                        )
                elif not product_uom.is_zero(qty):
                    self._create_stock_request_allocation(request, move, qty)
                free_qtys[move] -= qty
                pending_qty -= qty
        for allocs in open_moves.allocation_ids.grouped("stock_request_id").values():
            kept = allocs.browse()
            for alloc in allocs.sorted("requested_product_qty", reverse=True):
                same = kept.filtered(
                    lambda a, move=alloc.stock_move_id: a.stock_move_id == move
                )
                if same:
                    same.requested_product_uom_qty += alloc.requested_product_uom_qty
                    same.allocated_product_qty += alloc.allocated_product_qty
                elif not kept or not product_uom.is_zero(alloc.requested_product_qty):
                    kept |= alloc
            (allocs - kept).unlink()
            # The emptied moves are cancelled, and that would close the request
            if remaining_moves and not kept.stock_move_id <= remaining_moves:
                kept.stock_move_id = remaining_moves[0]

    @api.model
    def _prepare_purchase_order_line_from_procurement(
        self,
        product_id,
        product_qty,
        product_uom,
        location_dest_id,
        name,
        origin,
        company_id,
        values,
        po,
    ):
        vals = super()._prepare_purchase_order_line_from_procurement(
            product_id,
            product_qty,
            product_uom,
            location_dest_id,
            name,
            origin,
            company_id,
            values,
            po,
        )
        if "stock_request_id" in values:
            vals["stock_request_ids"] = [(4, values["stock_request_id"])]
        return vals

    @api.constrains("stock_request_ids")
    def _check_purchase_company_constrains(self):
        if any(
            any(req.company_id != pol.company_id for req in pol.stock_request_ids)
            for pol in self
        ):
            raise ValidationError(
                self.env._(
                    "You cannot link a purchase order line "
                    "to a stock request that belongs to "
                    "another company."
                )
            )
