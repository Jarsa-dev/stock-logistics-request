# Copyright 2020 Jarsa Sistemas, S.A. de C.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).

from lxml import etree

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import Form

from odoo.addons.stock_request.tests.test_stock_request import TestStockRequest


class TestStockRequestPartner(TestStockRequest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Test Partner"})
        cls.partner2 = cls.env["res.partner"].create({"name": "Test Partner 2"})

    def test_stock_request_partner_to_picking(self):
        vals = {
            "product_id": self.product.id,
            "product_uom_id": self.product.uom_id.id,
            "product_uom_qty": 5.0,
            "partner_id": self.partner.id,
        }
        request = (
            self.stock_request.with_user(self.stock_request_manager)
            .with_context(company_id=self.main_company.id)
            .create(vals)
        )
        self.product.route_ids = [Command.set(self.route.ids)]
        request.with_user(self.stock_request_manager).action_confirm()
        self.assertEqual(request.picking_ids.partner_id, self.partner)

    def test_stock_request_order(self):
        expected_date = fields.Datetime.now()
        product2 = self._create_product("SH2", "Shoes 2", False)
        reference = self.env["stock.reference"].create({"name": "Test Reference"})
        vals = {
            "partner_id": self.partner.id,
            "company_id": self.main_company.id,
            "warehouse_id": self.warehouse.id,
            "location_id": self.warehouse.lot_stock_id.id,
            "expected_date": expected_date,
            "reference_ids": [Command.set(reference.ids)],
            "stock_request_ids": [
                Command.create(
                    {
                        "partner_id": self.partner.id,
                        "product_id": self.product.id,
                        "product_uom_id": self.product.uom_id.id,
                        "product_uom_qty": 5.0,
                        "company_id": self.main_company.id,
                        "warehouse_id": self.warehouse.id,
                        "location_id": self.warehouse.lot_stock_id.id,
                        "expected_date": expected_date,
                        "reference_ids": [Command.set(reference.ids)],
                    },
                ),
                Command.create(
                    {
                        "partner_id": self.partner.id,
                        "product_id": product2.id,
                        "product_uom_id": product2.uom_id.id,
                        "product_uom_qty": 10.0,
                        "company_id": self.main_company.id,
                        "warehouse_id": self.warehouse.id,
                        "location_id": self.warehouse.lot_stock_id.id,
                        "expected_date": expected_date,
                        "reference_ids": [Command.set(reference.ids)],
                    },
                ),
            ],
        }
        order = self.request_order.with_user(self.stock_request_user).create(vals)
        order.partner_id = self.partner2
        order._onchange_partner_id()
        self.assertEqual(order.stock_request_ids.partner_id, self.partner2)
        with self.assertRaises(ValidationError):
            order.stock_request_ids[0].partner_id = self.partner
        self.product.route_ids = [Command.set(self.route.ids)]
        product2.route_ids = [Command.set(self.route.ids)]
        order = order.with_user(self.stock_request_manager)
        order.action_confirm()
        self.assertEqual(len(order.picking_ids), 1)
        self.assertEqual(order.picking_ids.partner_id, self.partner2)

    def test_stock_request_order_form(self):
        self.product.route_ids = [Command.set(self.route.ids)]
        order_form = Form(self.request_order.with_user(self.stock_request_user))
        order_form.partner_id = self.partner
        with order_form.stock_request_ids.new() as line_form:
            line_form.product_id = self.product
            line_form.product_uom_qty = 5.0
            self.assertEqual(line_form.partner_id, self.partner)
        order = order_form.save()
        self.assertEqual(order.stock_request_ids.partner_id, self.partner)
        with Form(order) as order_form:
            order_form.partner_id = self.partner2
        self.assertEqual(order.stock_request_ids.partner_id, self.partner2)
        order.action_confirm()
        self.assertEqual(order.sudo().picking_ids.partner_id, self.partner2)
        self.assertEqual(order.sudo().move_ids.partner_id, self.partner2)

    def test_stock_request_order_form_context(self):
        """The context replaced in the view only adds the partner"""

        def get_context(xmlid, xpath):
            arch = etree.fromstring(self.env.ref(xmlid).arch.encode())
            return "".join(arch.xpath(f"string({xpath})").split())

        original = get_context(
            "stock_request.stock_request_order_form",
            "//field[@name='stock_request_ids']/@context",
        )
        replaced = get_context(
            "stock_request_partner.stock_request_order_form",
            "//attribute[@name='context']",
        )
        self.assertEqual(replaced, original[:-1] + "'default_partner_id':partner_id,}")

    def _create_order(self, partner=None, reference=None):
        """Create an order with two lines as a user with only the basic group"""
        product2 = self._create_product("SH2", "Shoes 2", False)
        (self.product | product2).route_ids = [Command.set(self.route.ids)]
        common_vals = {
            "partner_id": partner and partner.id,
            "company_id": self.main_company.id,
            "warehouse_id": self.warehouse.id,
            "location_id": self.warehouse.lot_stock_id.id,
            "expected_date": fields.Datetime.now(),
            "reference_ids": [Command.set(reference.ids if reference else [])],
        }
        return self.request_order.with_user(self.stock_request_user).create(
            {
                **common_vals,
                "stock_request_ids": [
                    Command.create(
                        {
                            **common_vals,
                            "product_id": product.id,
                            "product_uom_id": product.uom_id.id,
                            "product_uom_qty": 5.0,
                        }
                    )
                    for product in (self.product, product2)
                ],
            }
        )

    def _check_single_picking(self, order):
        order = order.sudo()
        self.assertEqual(len(order.stock_request_ids), 2)
        self.assertEqual(len(order.picking_ids), 1)
        self.assertEqual(order.picking_ids.partner_id, order.partner_id)
        self.assertEqual(
            order.picking_ids.move_ids.product_id, order.stock_request_ids.product_id
        )

    def test_order_with_partner_single_picking(self):
        order = self._create_order(self.partner)
        order.action_confirm()
        self._check_single_picking(order)
        self.assertEqual(order.sudo().move_ids.reference_ids.name, order.name)

    def test_order_with_partner_lines_confirmed_separately(self):
        order = self._create_order(self.partner)
        for request in order.stock_request_ids:
            request.action_confirm()
        self._check_single_picking(order)

    def test_order_with_partner_confirmed_again(self):
        order = self._create_order(self.partner)
        order.action_confirm()
        picking = order.sudo().picking_ids
        reference = order.procurement_reference_id
        order.action_cancel()
        self.assertEqual(picking.state, "cancel")
        order.action_draft()
        order.action_confirm()
        self._check_single_picking(order)
        self.assertNotEqual(order.sudo().picking_ids, picking)
        self.assertEqual(order.procurement_reference_id, reference)

    def test_order_with_partner_keeps_user_reference(self):
        reference = self.env["stock.reference"].create({"name": "Test Reference"})
        order = self._create_order(self.partner, reference)
        order.action_confirm()
        self._check_single_picking(order)
        self.assertEqual(order.reference_ids, reference)
        self.assertEqual(order.sudo().move_ids.reference_ids, reference)
        self.assertFalse(order.procurement_reference_id)

    def test_orders_same_partner_do_not_share_picking(self):
        order = self._create_order(self.partner)
        order2 = self._create_order(self.partner)
        (order | order2).action_confirm()
        # A duplicated order must not be added to the picking of the original
        order3 = order.copy()
        order3.action_confirm()
        for rec in (order, order2, order3):
            self._check_single_picking(rec)
        self.assertEqual(len((order | order2 | order3).sudo().picking_ids), 3)

    def test_order_without_partner_has_no_reference(self):
        order = self._create_order()
        order.action_confirm()
        self.assertFalse(order.procurement_reference_id)
        self.assertFalse(order.sudo().move_ids.reference_ids)
        self.assertEqual(len(order.sudo().picking_ids), 2)
