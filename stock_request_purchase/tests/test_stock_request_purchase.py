# Copyright 2016-20 ForgeFlow S.L. (https://www.forgeflow.com)
# Copyright 2023 Tecnativa - Víctor Martínez
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl-3.0).

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import new_test_user

from odoo.addons.stock_request.tests.test_stock_request import TestStockRequest


class TestStockRequestPurchase(TestStockRequest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.route_buy = cls.warehouse.buy_pull_id.route_id
        cls.route_buy.product_selectable = True
        cls.supplier = cls.env["res.partner"].create({"name": "Supplier"})
        cls.product.write(
            {
                "route_ids": [(6, 0, cls.route_buy.ids)],
                "seller_ids": [(0, 0, {"partner_id": cls.supplier.id, "delay": 5})],
            }
        )
        cls.group_purchase_user = cls.env.ref("purchase.group_purchase_user")
        cls.stock_request_user.write({"group_ids": [(4, cls.group_purchase_user.id)]})
        cls.stock_request_manager.write(
            {"group_ids": [(4, cls.group_purchase_user.id)]}
        )

    def test_create_request_01(self):
        """Single Stock request with buy rule"""
        expected_date = fields.Datetime.now()
        vals = {
            "company_id": self.main_company.id,
            "warehouse_id": self.warehouse.id,
            "location_id": self.warehouse.lot_stock_id.id,
            "expected_date": expected_date,
            "stock_request_ids": [
                (
                    0,
                    0,
                    {
                        "product_id": self.product.id,
                        "product_uom_id": self.product.uom_id.id,
                        "product_uom_qty": 5.0,
                        "company_id": self.main_company.id,
                        "warehouse_id": self.warehouse.id,
                        "location_id": self.warehouse.lot_stock_id.id,
                        "expected_date": expected_date,
                    },
                )
            ],
        }

        order = (
            self.env["stock.request.order"]
            .with_user(self.stock_request_user)
            .create(vals)
        )

        order.action_confirm()
        self.assertEqual(order.state, "open")
        self.assertEqual(order.stock_request_ids.state, "open")

        order.invalidate_recordset()
        self.assertEqual(len(order.sudo().purchase_ids), 1)
        self.assertEqual(len(order.picking_ids), 0)
        self.assertEqual(len(order.move_ids), 0)
        self.assertEqual(len(order.stock_request_ids.sudo().purchase_ids), 1)
        self.assertEqual(len(order.stock_request_ids.picking_ids), 0)
        self.assertEqual(len(order.stock_request_ids.move_ids), 0)
        self.assertEqual(order.stock_request_ids.qty_in_progress, 0.0)

        purchase = order.sudo().purchase_ids[0]
        self.assertEqual(purchase.company_id, order.stock_request_ids[0].company_id)
        purchase.button_confirm()
        picking = purchase.picking_ids[0]
        picking.action_confirm()

        self.assertEqual(order.stock_request_ids.qty_in_progress, 5.0)
        self.assertEqual(order.stock_request_ids.qty_done, 0.0)

        picking.action_assign()
        packout1 = picking.move_line_ids[0]
        packout1.quantity = 5
        picking.button_validate()

        self.assertEqual(order.stock_request_ids.qty_in_progress, 0.0)
        self.assertEqual(
            order.stock_request_ids.qty_done, order.stock_request_ids.product_uom_qty
        )
        self.assertEqual(order.stock_request_ids.state, "done")
        self.assertEqual(order.state, "done")

    def test_create_request_02(self):
        """Multiple Stock requests with buy rule"""
        vals = {
            "product_id": self.product.id,
            "product_uom_id": self.product.uom_id.id,
            "product_uom_qty": 5.0,
            "company_id": self.main_company.id,
            "warehouse_id": self.warehouse.id,
            "location_id": self.warehouse.lot_stock_id.id,
        }

        stock_request_1 = self.stock_request.with_user(self.stock_request_user).create(
            vals
        )
        stock_request_2 = self.stock_request.with_user(
            self.stock_request_manager
        ).create(vals)

        stock_request_1.action_confirm()
        self.assertEqual(
            sum(stock_request_1.sudo().purchase_line_ids.mapped("product_qty")), 5
        )

        stock_request_2.with_user(self.stock_request_manager).sudo().action_confirm()

        self.assertEqual(
            sum(stock_request_2.sudo().purchase_line_ids.mapped("product_qty")), 10
        )

        stock_request_1.invalidate_recordset()
        stock_request_2.invalidate_recordset()

        self.assertEqual(len(stock_request_1.sudo().purchase_ids), 1)
        self.assertEqual(len(stock_request_2.sudo().purchase_ids), 1)
        self.assertEqual(len(stock_request_1.sudo().purchase_ids), 1)
        self.assertEqual(len(stock_request_2.sudo().purchase_line_ids), 1)
        self.assertEqual(
            stock_request_1.sudo().purchase_ids, stock_request_2.sudo().purchase_ids
        )
        self.assertEqual(
            stock_request_1.sudo().purchase_line_ids,
            stock_request_2.sudo().purchase_line_ids,
        )

        purchase = stock_request_1.sudo().purchase_ids[0]

        purchase.button_confirm()
        picking = purchase.picking_ids[0]
        picking.action_confirm()

        self.assertEqual(stock_request_1.qty_in_progress, 5.0)
        self.assertEqual(stock_request_1.qty_done, 0.0)
        self.assertEqual(stock_request_2.qty_in_progress, 5.0)
        self.assertEqual(stock_request_2.qty_done, 0.0)

        picking.action_assign()
        packout1 = picking.move_line_ids[0]
        packout1.quantity = 10
        picking.button_validate()

        self.assertEqual(stock_request_1.qty_in_progress, 0.0)
        self.assertEqual(stock_request_1.qty_done, stock_request_1.product_uom_qty)

        self.assertEqual(stock_request_2.qty_in_progress, 0.0)
        self.assertEqual(stock_request_2.qty_done, stock_request_2.product_uom_qty)

    def test_create_request_cancel_purchase(self):
        vals = {
            "product_id": self.product.id,
            "product_uom_id": self.product.uom_id.id,
            "product_uom_qty": 5.0,
            "company_id": self.main_company.id,
            "warehouse_id": self.warehouse.id,
            "location_id": self.warehouse.lot_stock_id.id,
        }
        stock_request = self.stock_request.with_user(self.stock_request_user).create(
            vals
        )
        stock_request.action_confirm()
        self.assertEqual(stock_request.purchase_ids.state, "draft")
        stock_request.action_cancel()
        self.assertEqual(stock_request.purchase_ids.state, "cancel")

    def test_unlink_purchase_order_line(self):
        """
        Test that when a purchase order line is unlinked,
        the related stock requests are cancelled
        """
        expected_date = fields.Datetime.now()
        product2 = self._create_product(
            "P2",
            "product2",
            False,
            route_ids=[(6, 0, self.route_buy.ids)],
            seller_ids=[(0, 0, {"partner_id": self.supplier.id, "delay": 5})],
        )
        vals = {
            "company_id": self.main_company.id,
            "warehouse_id": self.warehouse.id,
            "location_id": self.warehouse.lot_stock_id.id,
            "expected_date": expected_date,
            "stock_request_ids": [
                (
                    0,
                    0,
                    {
                        "product_id": self.product.id,
                        "product_uom_id": self.product.uom_id.id,
                        "product_uom_qty": 10.0,
                        "company_id": self.main_company.id,
                        "warehouse_id": self.warehouse.id,
                        "location_id": self.warehouse.lot_stock_id.id,
                        "expected_date": expected_date,
                    },
                ),
                (
                    0,
                    0,
                    {
                        "product_id": product2.id,
                        "product_uom_id": product2.uom_id.id,
                        "product_uom_qty": 20.0,
                        "company_id": self.main_company.id,
                        "warehouse_id": self.warehouse.id,
                        "location_id": self.warehouse.lot_stock_id.id,
                        "expected_date": expected_date,
                    },
                ),
            ],
        }

        order = (
            self.env["stock.request.order"]
            .with_user(self.stock_request_user)
            .create(vals)
        )

        order.action_confirm()
        self.assertEqual(order.state, "open")
        self.assertEqual(len(order.purchase_ids), 1)
        purchase = order.purchase_ids[0]
        purchase_line1 = purchase.order_line.filtered(
            lambda x: x.product_id == self.product
        )
        purchase_line2 = purchase.order_line.filtered(
            lambda x: x.product_id == product2
        )
        stock_request1 = order.stock_request_ids.filtered(
            lambda x: x.product_id == self.product
        )
        stock_request2 = order.stock_request_ids.filtered(
            lambda x: x.product_id == product2
        )
        purchase_line1.sudo().unlink()
        self.assertEqual(stock_request1.state, "cancel")
        self.assertEqual(order.state, "open")
        purchase_line2.sudo().unlink()
        self.assertEqual(stock_request2.state, "cancel")
        self.assertEqual(order.state, "cancel")

    def test_view_actions(self):
        expected_date = fields.Datetime.now()
        vals = {
            "company_id": self.main_company.id,
            "warehouse_id": self.warehouse.id,
            "location_id": self.warehouse.lot_stock_id.id,
            "expected_date": expected_date,
            "stock_request_ids": [
                (
                    0,
                    0,
                    {
                        "product_id": self.product.id,
                        "product_uom_id": self.product.uom_id.id,
                        "product_uom_qty": 5.0,
                        "company_id": self.main_company.id,
                        "warehouse_id": self.warehouse.id,
                        "location_id": self.warehouse.lot_stock_id.id,
                        "expected_date": expected_date,
                    },
                )
            ],
        }

        order = self.env["stock.request.order"].sudo().create(vals)

        order.action_confirm()

        stock_request = order.stock_request_ids

        action = stock_request.action_view_purchase()

        self.assertEqual(action["domain"], "[]")
        self.assertEqual("views" in action, True)
        self.assertEqual(action["res_id"], stock_request.purchase_ids[0].id)

        action = stock_request.purchase_ids[0].action_view_stock_request()
        self.assertEqual(action["type"], "ir.actions.act_window")
        self.assertEqual(action["res_id"], stock_request.id)

        action = order.action_view_purchase()

        self.assertEqual(action["domain"], "[]")
        self.assertEqual("views" in action, True)
        self.assertEqual(action["res_id"], order.purchase_ids[0].id)

    def test_read_access_purchase_user(self):
        stock_request = self.stock_request.create(
            {
                "product_id": self.product.id,
                "product_uom_id": self.product.uom_id.id,
                "product_uom_qty": 5.0,
                "requested_by": self.stock_request_manager.id,
            }
        )
        purchase_user = new_test_user(
            self.env, login="purchase_user", groups="purchase.group_purchase_user"
        )
        both_user = new_test_user(
            self.env,
            login="stock_request_purchase_user",
            groups="stock_request.group_stock_request_user,"
            "purchase.group_purchase_user",
        )
        domain = [("id", "=", stock_request.id)]
        self.assertEqual(
            self.stock_request.with_user(purchase_user).search(domain), stock_request
        )
        # A requester that is also a purchase user only reads their own or
        # followed requests
        self.assertFalse(self.stock_request.with_user(both_user).search(domain))
        stock_request.message_subscribe(partner_ids=both_user.partner_id.ids)
        self.assertEqual(
            self.stock_request.with_user(both_user).search(domain), stock_request
        )

    def test_allocation_in_request_uom(self):
        dozen = self.env.ref("uom.product_uom_dozen")
        stock_request = self.stock_request.sudo().create(
            {
                "product_id": self.product.id,
                "product_uom_id": dozen.id,
                "product_uom_qty": 1.0,
                "company_id": self.main_company.id,
                "warehouse_id": self.warehouse.id,
                "location_id": self.warehouse.lot_stock_id.id,
            }
        )
        stock_request.action_confirm()
        stock_request.purchase_ids.button_confirm()
        allocation = stock_request.allocation_ids
        # The allocation is expressed in the UoM of the request
        self.assertEqual(allocation.requested_product_uom_qty, 1.0)
        self.assertEqual(allocation.requested_product_qty, 12.0)
        self.assertEqual(stock_request.qty_in_progress, 1.0)

    def test_reduce_received_line_does_not_allocate_return(self):
        stock_request = self.stock_request.sudo().create(
            {
                "product_id": self.product.id,
                "product_uom_id": self.product.uom_id.id,
                "product_uom_qty": 5.0,
                "company_id": self.main_company.id,
                "warehouse_id": self.warehouse.id,
                "location_id": self.warehouse.lot_stock_id.id,
            }
        )
        stock_request.action_confirm()
        purchase = stock_request.purchase_ids
        purchase.button_confirm()
        picking = purchase.picking_ids
        picking.move_ids.quantity = 5.0
        picking.button_validate()
        purchase.order_line.product_qty = 0.0
        # Odoo creates a return to the vendor, which is not part of the request
        return_move = purchase.order_line.move_ids - picking.move_ids
        self.assertTrue(return_move)
        self.assertFalse(return_move.allocation_ids)
        self.assertEqual(stock_request.state, "done")
        self.assertEqual(stock_request.qty_done, 5.0)

    def test_confirm_purchase_as_manager(self):
        """A stock request manager with purchase rights confirms without sudo"""
        stock_request = self.stock_request.with_user(self.stock_request_user).create(
            {
                "product_id": self.product.id,
                "product_uom_id": self.product.uom_id.id,
                "product_uom_qty": 5.0,
                "company_id": self.main_company.id,
                "warehouse_id": self.warehouse.id,
                "location_id": self.warehouse.lot_stock_id.id,
            }
        )
        stock_request.action_confirm()
        purchase = stock_request.sudo().purchase_ids
        purchase.with_user(self.stock_request_manager).button_confirm()
        self.assertEqual(purchase.state, "purchase")
        self.assertEqual(
            purchase.order_line.move_ids.allocation_ids.stock_request_id,
            stock_request,
        )
        self.assertEqual(stock_request.qty_in_progress, 5.0)

    def _create_purchase_from_requests(self, count=1, **vals):
        """Requests of the stock request user, bought in the same line"""
        requests = self.stock_request.with_user(self.stock_request_user).create(
            [
                {
                    "product_id": self.product.id,
                    "product_uom_id": self.product.uom_id.id,
                    "product_uom_qty": 5.0,
                    "company_id": self.main_company.id,
                    "warehouse_id": self.warehouse.id,
                    "location_id": self.warehouse.lot_stock_id.id,
                    **vals,
                }
                for _i in range(count)
            ]
        )
        requests.action_confirm()
        purchase = requests.sudo().purchase_ids
        self.assertEqual(len(purchase.order_line), 1)
        self.env.invalidate_all()
        return requests, purchase

    def _new_buyer(self, *extra_groups):
        return new_test_user(
            self.env,
            login="buyer",
            groups=",".join(["purchase.group_purchase_user", *extra_groups]),
        )

    def test_confirm_purchase_as_buyer(self):
        """A buyer without stock request nor inventory groups confirms"""
        requests, purchase = self._create_purchase_from_requests(count=2)
        buyer = self._new_buyer()
        purchase.with_user(buyer).button_confirm()
        self.assertEqual(purchase.state, "purchase")
        allocations = purchase.order_line.move_ids.allocation_ids
        self.assertEqual(len(allocations), 2)
        self.assertEqual(allocations.stock_request_id, requests)
        self.assertEqual(requests.mapped("qty_in_progress"), [5.0, 5.0])
        with self.assertRaises(AccessError):
            self.env["stock.request.allocation"].with_user(buyer).create(
                {
                    "stock_request_id": requests[0].id,
                    "stock_move_id": purchase.order_line.move_ids.id,
                    "requested_product_uom_qty": 1.0,
                }
            )

    def test_confirm_purchase_as_buyer_and_requester(self):
        """The requests of other users are allocated, although not readable"""
        requests, purchase = self._create_purchase_from_requests()
        buyer = self._new_buyer("stock_request.group_stock_request_user")
        self.assertFalse(purchase.order_line.with_user(buyer).stock_request_ids)
        purchase.with_user(buyer).button_confirm()
        self.assertEqual(purchase.state, "purchase")
        self.assertEqual(
            purchase.order_line.move_ids.allocation_ids.stock_request_id, requests
        )
        self.assertEqual(requests.qty_in_progress, 5.0)

    def _assert_allocated(self, requests, purchase, expected):
        """Check the allocated quantity of each request, in the product UoM, and
        that no open move has more allocated than its own quantity nor more than
        one allocation per request"""
        self.env.invalidate_all()
        self.assertEqual(
            [
                sum(
                    alloc.allocated_product_qty + alloc.open_product_qty
                    for alloc in request.sudo().allocation_ids
                )
                for request in requests
            ],
            expected,
        )
        for move in purchase.order_line.move_ids:
            self.assertLessEqual(
                sum(move.allocation_ids.mapped("open_product_qty")), move.product_qty
            )
        open_allocs = purchase.order_line.move_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
        ).allocation_ids
        for allocs in open_allocs.grouped("stock_request_id").values():
            self.assertEqual(len(allocs), len(allocs.stock_move_id))
            # An empty allocation is only kept if the request has no other
            self.assertTrue(len(allocs) == 1 or all(allocs.mapped("open_product_qty")))

    def _receive(self, purchase, qty, cancel_backorder=False):
        move = purchase.order_line.move_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
        )
        move.quantity = qty
        move.picked = True
        move._action_done(cancel_backorder=cancel_backorder)

    def _check_increase_confirmed_purchase(self, buyer):
        requests, purchase = self._create_purchase_from_requests(count=2)
        purchase.button_confirm()
        self.env.invalidate_all()
        purchase.order_line.with_user(buyer).product_qty = 12.0
        # The new move is merged into the open one, with its allocations
        move = purchase.order_line.move_ids
        self.assertEqual(len(move), 1)
        self.assertEqual(move.product_uom_qty, 12.0)
        self._assert_allocated(requests, purchase, [5.0, 7.0])
        self.env.invalidate_all()
        purchase.order_line.with_user(buyer).product_qty = 7.0
        self._assert_allocated(requests, purchase, [5.0, 2.0])
        self.env.invalidate_all()
        purchase.order_line.with_user(buyer).product_qty = 0.0
        self.assertEqual(move.state, "cancel")
        self.assertEqual(requests.mapped("state"), ["cancel", "cancel"])

    def test_increase_confirmed_purchase_as_buyer(self):
        self._check_increase_confirmed_purchase(self._new_buyer())

    def test_increase_confirmed_purchase_as_buyer_and_requester(self):
        self._check_increase_confirmed_purchase(
            self._new_buyer("stock_request.group_stock_request_user")
        )

    def test_picking_policy_of_receipt(self):
        """The receipt follows the policy of the request, not the one of its
        operation type, also for a buyer without stock request groups"""
        self.warehouse.in_type_id.move_type = "direct"
        requests, purchase = self._create_purchase_from_requests(picking_policy="one")
        purchase = purchase.with_user(self._new_buyer())
        purchase.button_confirm()
        receipt = purchase.picking_ids
        self.assertEqual(receipt.sudo().move_ids.stock_request_ids, requests)
        self.assertEqual(receipt.move_type, "one")
        purchase.order_line.product_qty = 8.0
        self.assertEqual(purchase.picking_ids, receipt)
        self.assertEqual(receipt.move_ids.product_uom_qty, 8.0)
        self.assertEqual(receipt.move_type, "one")
        receipt.sudo().move_ids.write({"quantity": 3.0, "picked": True})
        receipt.sudo()._action_done()
        backorder = purchase.picking_ids - receipt
        self.assertEqual(backorder.move_ids.product_uom_qty, 5.0)
        self.assertEqual(backorder.move_type, "one")

    def test_confirm_purchase_received_by_other_company(self):
        _requests, purchase = self._create_purchase_from_requests()
        purchase.picking_type_id = self.wh2.in_type_id
        with self.assertRaisesRegex(ValidationError, "company of the stock request"):
            purchase.button_confirm()

    def test_change_confirmed_line_one_request(self):
        requests, purchase = self._create_purchase_from_requests()
        purchase.button_confirm()
        line = purchase.order_line
        for qty in (8.0, 5.0, 3.0, 5.0, 8.0, 6.0, 8.0):
            line.product_qty = qty
            self._assert_allocated(requests, purchase, [qty])
            self.assertEqual(requests.qty_in_progress, qty)
        self._receive(purchase, 8.0)
        self.assertEqual(requests.qty_done, 8.0)
        self.assertEqual(requests.state, "done")

    def test_change_confirmed_line_several_requests(self):
        requests, purchase = self._create_purchase_from_requests(count=2)
        purchase.button_confirm()
        line = purchase.order_line
        self._assert_allocated(requests, purchase, [5.0, 5.0])
        for qty, expected in (
            (7.0, [5.0, 2.0]),
            (10.0, [5.0, 5.0]),
            (12.0, [5.0, 7.0]),
            (4.0, [4.0, 0.0]),
            (10.0, [5.0, 5.0]),
            (5.0, [5.0, 0.0]),
        ):
            line.product_qty = qty
            self._assert_allocated(requests, purchase, expected)
        # Nothing is left to receive for the second request
        self._receive(purchase, 5.0)
        self.assertEqual(requests.mapped("state"), ["done", "cancel"])

    def test_change_confirmed_line_several_times(self):
        requests, purchase = self._create_purchase_from_requests(count=2)
        purchase.button_confirm()
        line = purchase.order_line
        for _i in range(3):
            for qty, expected in (
                (14.0, [5.0, 9.0]),
                (6.0, [5.0, 1.0]),
                (4.0, [4.0, 0.0]),
            ):
                line.product_qty = qty
                self._assert_allocated(requests, purchase, expected)
                self.assertEqual(len(line.move_ids.allocation_ids), 2)

    def test_change_confirmed_line_with_other_qty(self):
        """The quantity not bought for the requests is never allocated"""
        requests, purchase = self._create_purchase_from_requests()
        line = purchase.order_line
        line.product_qty = 15.0
        purchase.button_confirm()
        self._assert_allocated(requests, purchase, [5.0])
        # With 3 the line is fully allocated, so from there on the request takes
        # the surplus, like in any other fully allocated line
        for qty, expected in ((20.0, 5.0), (6.0, 5.0), (3.0, 3.0), (15.0, 15.0)):
            line.product_qty = qty
            self._assert_allocated(requests, purchase, [expected])

    def test_confirm_line_below_requests(self):
        requests, purchase = self._create_purchase_from_requests(count=2)
        purchase.order_line.product_qty = 5.0
        purchase.button_confirm()
        self._assert_allocated(requests, purchase, [5.0, 0.0])
        self._receive(purchase, 5.0)
        self.assertEqual(requests.mapped("state"), ["done", "cancel"])

    def test_change_confirmed_line_partially_received(self):
        requests, purchase = self._create_purchase_from_requests(count=2)
        purchase.button_confirm()
        line = purchase.order_line
        self._receive(purchase, 6.0)
        self._assert_allocated(requests, purchase, [5.0, 5.0])
        for qty, expected in (
            (13.0, [5.0, 8.0]),
            (8.0, [5.0, 3.0]),
            (10.0, [5.0, 5.0]),
            (4.0, [5.0, 1.0]),
        ):
            line.product_qty = qty
            self._assert_allocated(requests, purchase, expected)
        returns = line.move_ids.filtered(lambda m: m.location_dest_usage == "supplier")
        self.assertEqual(returns.product_uom_qty, 2.0)
        self.assertFalse(returns.allocation_ids)

    def test_increase_confirmed_line_after_return(self):
        """What replaces a returned quantity was already allocated"""
        requests, purchase = self._create_purchase_from_requests()
        purchase.button_confirm()
        line = purchase.order_line
        self._receive(purchase, 5.0)
        line.product_qty = 2.0
        self._receive(purchase, 3.0)
        line.product_qty = 5.0
        self._assert_allocated(requests, purchase, [5.0])
        line.product_qty = 6.0
        self._assert_allocated(requests, purchase, [6.0])

    def test_increase_confirmed_line_after_cancelled_receipt(self):
        """The cancelled quantity is pending to allocate again"""
        requests, purchase = self._create_purchase_from_requests()
        purchase.button_confirm()
        self._receive(purchase, 3.0, cancel_backorder=True)
        self._assert_allocated(requests, purchase, [3.0])
        purchase.order_line.product_qty = 7.0
        self._assert_allocated(requests, purchase, [5.0])

    def test_decrease_confirmed_line_with_several_open_moves(self):
        requests, purchase = self._create_purchase_from_requests(count=2)
        purchase.button_confirm()
        line = purchase.order_line
        first_move = line.move_ids
        # Another description prevents merging the new move
        first_move.description_picking = "Other description"
        line.product_qty = 20.0
        self.assertEqual(len(line.move_ids), 2)
        self._assert_allocated(requests, purchase, [5.0, 15.0])
        # The first move is cancelled, but the first request is kept
        line.product_qty = 8.0
        self.assertEqual(first_move.state, "cancel")
        self._assert_allocated(requests, purchase, [5.0, 3.0])
        self.assertEqual(requests.mapped("state"), ["open", "open"])

    def _check_empty_allocation_in_open_move(self, initial_qty):
        requests, purchase = self._create_purchase_from_requests(count=2)
        line = purchase.order_line
        line.product_qty = initial_qty
        purchase.button_confirm()
        first_move = line.move_ids
        first_move.description_picking = "Other description"
        line.product_qty = initial_qty + 10.0
        second_move = line.move_ids - first_move
        line.product_qty = 4.0
        self.assertEqual(first_move.state, "cancel")
        self._assert_allocated(requests, purchase, [4.0, 0.0])
        self.assertEqual(second_move.allocation_ids.stock_request_id, requests)
        self.assertEqual(requests.mapped("state"), ["open", "open"])
        self._receive(purchase, 4.0)
        self.assertEqual(requests.mapped("state"), ["done", "cancel"])

    def test_empty_allocation_in_open_move(self):
        self._check_empty_allocation_in_open_move(10.0)

    def test_empty_allocation_moved_to_open_move(self):
        """The second move has nothing allocated before decreasing the line"""
        self._check_empty_allocation_in_open_move(11.0)

    def test_increase_confirmed_line_with_cancelled_request(self):
        """A request closed for lack of quantity is fulfilled if it is bought"""
        requests, purchase = self._create_purchase_from_requests(count=2)
        purchase.button_confirm()
        purchase.order_line.product_qty = 5.0
        self._receive(purchase, 2.0)
        self.assertEqual(requests.mapped("state"), ["open", "cancel"])
        purchase.order_line.product_qty = 10.0
        self._assert_allocated(requests, purchase, [5.0, 5.0])
        self._receive(purchase, 8.0)
        self.assertEqual(requests.mapped("state"), ["done", "done"])

    def test_change_confirmed_line_in_other_uom(self):
        """Request in units, purchase line in dozens"""
        dozen = self.env.ref("uom.product_uom_dozen")
        requests, purchase = self._create_purchase_from_requests(count=2)
        line = purchase.order_line
        line.write({"uom_id": dozen.id, "product_qty": 1.0})
        purchase.button_confirm()
        self._assert_allocated(requests, purchase, [5.0, 5.0])
        for qty, expected in ((2.0, [5.0, 5.0]), (0.5, [5.0, 1.0]), (1.5, [5.0, 13.0])):
            line.product_qty = qty
            self._assert_allocated(requests, purchase, expected)

    def test_change_confirmed_line_two_steps_reception(self):
        self.warehouse.reception_steps = "two_steps"
        requests, purchase = self._create_purchase_from_requests()
        purchase.button_confirm()
        self._receive(purchase, 5.0)
        self.assertEqual(requests.qty_in_progress, 5.0)
        purchase.order_line.product_qty = 8.0
        self.assertEqual(requests.qty_in_progress, 8.0)
        purchase.order_line.product_qty = 5.0
        self.assertEqual(requests.qty_in_progress, 5.0)
        self.assertEqual(requests.state, "open")

    def test_change_confirmed_line_request_in_dozens(self):
        dozen = self.env.ref("uom.product_uom_dozen")
        requests = self.stock_request.create(
            {
                "product_id": self.product.id,
                "product_uom_id": dozen.id,
                "product_uom_qty": 1.0,
                "company_id": self.main_company.id,
                "warehouse_id": self.warehouse.id,
                "location_id": self.warehouse.lot_stock_id.id,
            }
        )
        requests.action_confirm()
        purchase = requests.purchase_ids
        line = purchase.order_line
        line.write({"uom_id": self.product.uom_id.id, "product_qty": 12.0})
        purchase.button_confirm()
        for qty in (18.0, 9.0, 12.0):
            line.product_qty = qty
            self._assert_allocated(requests, purchase, [qty])
            self.assertEqual(
                sum(requests.allocation_ids.mapped("requested_product_uom_qty")),
                qty / 12,
            )

    def _check_unlink_purchase_order_line(self, buyer):
        requests, purchase = self._create_purchase_from_requests(count=2)
        for method, args in (("action_cancel", []), ("write", [{"state": "cancel"}])):
            with self.assertRaises(AccessError):
                getattr(requests.with_user(buyer), method)(*args)
        self.assertEqual(requests.mapped("state"), ["open", "open"])
        purchase.with_user(buyer).order_line.unlink()
        self.assertFalse(purchase.order_line)
        self.assertEqual(requests.mapped("state"), ["cancel", "cancel"])

    def test_unlink_purchase_order_line_as_buyer(self):
        self._check_unlink_purchase_order_line(self._new_buyer())

    def test_unlink_purchase_order_line_as_buyer_and_requester(self):
        self._check_unlink_purchase_order_line(
            self._new_buyer("stock_request.group_stock_request_user")
        )
