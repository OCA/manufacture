# Copyright 2026 Tecnativa - Carlos Dauden
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tools import float_compare


class MrpProductChange(models.TransientModel):
    _name = "mrp.product.change"
    _description = "Change the product or the lot/serial number of stock"

    quant_id = fields.Many2one(
        comodel_name="stock.quant",
        string="Stock to Change",
        required=True,
        default=lambda self: self._default_quant_id(),
    )
    quant_id_domain = fields.Binary(compute="_compute_quant_id_domain")
    product_id = fields.Many2one(related="quant_id.product_id")
    product_uom_id = fields.Many2one(related="quant_id.product_uom_id")
    product_uom_category_id = fields.Many2one(
        related="quant_id.product_uom_id.category_id"
    )
    lot_id = fields.Many2one(related="quant_id.lot_id")
    location_id = fields.Many2one(related="quant_id.location_id")
    company_id = fields.Many2one(related="quant_id.company_id")
    quantity = fields.Float(
        compute="_compute_quantity",
        store=True,
        precompute=True,
        readonly=False,
        required=True,
        digits="Product Unit of Measure",
    )
    new_product_id = fields.Many2one(
        comodel_name="product.product",
        string="New Product",
        compute="_compute_new_product_id",
        store=True,
        precompute=True,
        readonly=False,
        required=True,
        domain="[('is_storable', '=', True), "
        "('uom_id.category_id', '=', product_uom_category_id), "
        "('company_id', 'in', [company_id, False])]",
    )
    new_product_tracking = fields.Selection(related="new_product_id.tracking")
    new_product_cost_method = fields.Selection(related="new_product_id.cost_method")
    new_lot_name = fields.Char(
        string="New Lot/Serial Number",
        compute="_compute_new_lot_name",
        store=True,
        precompute=True,
        readonly=False,
    )
    location_dest_id = fields.Many2one(
        comodel_name="stock.location",
        string="Destination Location",
        compute="_compute_location_dest_id",
        store=True,
        precompute=True,
        readonly=False,
        required=True,
        domain="[('usage', '=', 'internal'), "
        "('company_id', 'in', [company_id, False])]",
    )
    picking_type_id = fields.Many2one(
        comodel_name="stock.picking.type",
        string="Operation Type",
        compute="_compute_picking_type_id",
        store=True,
        precompute=True,
        readonly=False,
        required=True,
        domain="[('code', '=', 'mrp_operation'), ('company_id', '=', company_id)]",
    )
    extra_cost = fields.Float(
        string="Extra Unit Cost",
        digits="Product Price",
        help="Cost added to each unit of the new product, e.g. the cost of a "
        "repair. Only for products with FIFO or average costing.",
    )

    @api.model
    def _get_quant_domain(self):
        """Stock owned by the company: consigned stock is not valued"""
        return [
            ("location_id.usage", "=", "internal"),
            ("quantity", ">", 0),
            ("owner_id", "=", False),
        ]

    @api.model
    def _get_active_quant_domain(self):
        """Stock of the records the wizard is opened from"""
        active_ids = self.env.context.get("active_ids", [])
        field_name = {"stock.quant": "id", "stock.lot": "lot_id"}.get(
            self.env.context.get("active_model")
        )
        return [(field_name, "in", active_ids)] if field_name else []

    @api.model
    def _default_quant_id(self):
        active_domain = self._get_active_quant_domain()
        if not active_domain:
            return False
        quants = self.env["stock.quant"].search(
            self._get_quant_domain() + active_domain
        )
        return quants.id if len(quants) == 1 else False

    # Without a field to depend on, the form would get it empty
    @api.depends("quant_id")
    @api.depends_context("active_model", "active_ids")
    def _compute_quant_id_domain(self):
        self.quant_id_domain = (
            self._get_quant_domain() + self._get_active_quant_domain()
        )

    @api.depends("quant_id")
    def _compute_quantity(self):
        for wizard in self:
            wizard.quantity = wizard.quant_id.available_quantity

    @api.depends("quant_id")
    def _compute_new_product_id(self):
        for wizard in self:
            wizard.new_product_id = wizard.product_id

    @api.depends("quant_id", "new_product_id")
    def _compute_new_lot_name(self):
        for wizard in self:
            if wizard.new_product_tracking == "none" or (
                wizard.new_product_id == wizard.product_id
            ):
                wizard.new_lot_name = False
            else:
                wizard.new_lot_name = wizard.lot_id.name

    @api.depends("quant_id", "picking_type_id")
    def _compute_location_dest_id(self):
        for wizard in self:
            location = wizard.location_id
            # Stock out of any warehouse, e.g. returns, enters the warehouse
            wizard.location_dest_id = (
                location
                if location.warehouse_id
                else wizard.picking_type_id.default_location_dest_id or location
            )

    @api.depends("quant_id")
    def _compute_picking_type_id(self):
        for wizard in self:
            picking_types = self.env["stock.picking.type"].search(
                [
                    ("code", "=", "mrp_operation"),
                    ("company_id", "=", wizard.company_id.id),
                ]
            )
            warehouse = wizard.location_id.warehouse_id
            wizard.picking_type_id = (
                picking_types.filtered(lambda t, w=warehouse: t.warehouse_id == w)
                or picking_types
            )[:1]

    def _check_change(self):
        self.ensure_one()
        if not self.quant_id.filtered_domain(self._get_quant_domain()):
            raise UserError(
                self.env._(
                    "The stock of %(product)s %(lot)s in %(location)s can not be "
                    "changed: it must be a positive quantity in an internal "
                    "location without owner.",
                    product=self.product_id.display_name,
                    lot=self.lot_id.name or "",
                    location=self.location_id.display_name,
                )
            )
        rounding = self.product_uom_id.rounding
        if float_compare(self.quantity, 0, precision_rounding=rounding) <= 0:
            raise UserError(
                self.env._(
                    "The quantity of %(product)s %(lot)s to change must be "
                    "positive, not %(quantity)s (%(available)s available in "
                    "%(location)s).",
                    product=self.product_id.display_name,
                    lot=self.lot_id.name or "",
                    quantity=self.quantity,
                    available=self.quant_id.available_quantity,
                    location=self.location_id.display_name,
                )
            )
        if self.new_product_tracking == "serial" and float_compare(
            self._get_new_quantity(), 1, precision_rounding=rounding
        ):
            raise UserError(
                self.env._(
                    "%(product)s is tracked by serial number, so the quantity "
                    "to change must be 1, not %(quantity)s.",
                    product=self.new_product_id.display_name,
                    quantity=self._get_new_quantity(),
                )
            )
        if self.new_product_tracking != "none" and not self.new_lot_name:
            raise UserError(
                self.env._(
                    "Set the lot/serial number of %(product)s.",
                    product=self.new_product_id.display_name,
                )
            )
        if self.new_product_id == self.product_id and (self.new_lot_name or False) == (
            self.lot_id.name or False
        ):
            raise UserError(
                self.env._(
                    "Choose another product or another lot/serial number: "
                    "%(product)s %(lot)s would not change.",
                    product=self.product_id.display_name,
                    lot=self.lot_id.name or "",
                )
            )

    def _get_new_quantity(self):
        self.ensure_one()
        return self.product_uom_id._compute_quantity(
            self.quantity, self.new_product_id.uom_id
        )

    def _get_new_lot(self):
        self.ensure_one()
        if self.new_product_tracking == "none":
            return self.env["stock.lot"]
        lot = self.env["stock.lot"].search(
            [
                ("product_id", "=", self.new_product_id.id),
                ("name", "=", self.new_lot_name),
                *self.env["stock.lot"]._check_company_domain(self.company_id),
            ],
            limit=1,
        )
        if (
            lot
            and self.new_product_tracking == "serial"
            and lot.quant_ids.filtered(
                lambda quant: quant.location_id.usage == "internal"
                and quant.quantity > 0
            )
        ):
            raise UserError(
                self.env._(
                    "The serial number %(lot)s of %(product)s is already in stock.",
                    lot=lot.name,
                    product=self.new_product_id.display_name,
                )
            )
        return lot or self.env["stock.lot"].create(
            {
                "name": self.new_lot_name,
                "product_id": self.new_product_id.id,
                "company_id": self.company_id.id,
            }
        )

    def _prepare_production_vals(self):
        self.ensure_one()
        return {
            "product_id": self.new_product_id.id,
            "product_qty": self._get_new_quantity(),
            "product_uom_id": self.new_product_id.uom_id.id,
            # A bill of materials of the new product would replace the
            # component taken from the stock to change
            "bom_id": False,
            "picking_type_id": self.picking_type_id.id,
            "location_src_id": self.location_id.id,
            "location_dest_id": self.location_dest_id.id,
            "company_id": self.company_id.id,
            "extra_cost": self.extra_cost,
            "origin": self.lot_id.name or self.product_id.display_name,
        }

    def _reserve_stock_to_change(self, move):
        """Consume the stock chosen, not what the removal strategy reserved"""
        self.ensure_one()
        move._do_unreserve()
        move._update_reserved_quantity(
            self.quantity,
            self.location_id,
            lot_id=self.lot_id,
            package_id=self.quant_id.package_id,
        )
        if float_compare(
            move.quantity,
            self.quantity,
            precision_rounding=self.product_uom_id.rounding,
        ):
            raise UserError(
                self.env._(
                    "Only %(available)s %(uom)s of %(product)s %(lot)s are available "
                    "in %(location)s, and %(quantity)s are needed.",
                    available=move.quantity,
                    uom=self.product_uom_id.name,
                    product=self.product_id.display_name,
                    lot=self.lot_id.name or "",
                    location=self.location_id.display_name,
                    quantity=self.quantity,
                )
            )

    def action_apply(self):
        self.ensure_one()
        self._check_change()
        production = self.env["mrp.production"].create(self._prepare_production_vals())
        production.move_raw_ids = [
            Command.create(
                production._get_move_raw_values(
                    self.product_id, self.quantity, self.product_uom_id
                )
            )
        ]
        production.with_context(mrp_product_change=True).action_confirm()
        # Set once confirmed, as users do: mrp_restrict_lot would put the lot in
        # the finished move line on confirmation, and Odoo would then refuse it
        # as already produced
        production.lot_producing_id = self._get_new_lot()
        self._reserve_stock_to_change(production.move_raw_ids)
        res = production.with_context(skip_redirection=True).button_mark_done()
        if production.state != "done":
            # Do not leave a confirmed order that keeps the stock reserved
            raise UserError(
                self.env._(
                    "The manufacturing order that changes %(product)s %(lot)s could "
                    "not be finished, so nothing has been changed.",
                    product=self.product_id.display_name,
                    lot=self.lot_id.name or "",
                )
            )
        action = self.env["ir.actions.actions"]._for_xml_id("mrp.mrp_production_action")
        action.update(
            {
                "views": [(False, "form")],
                "view_mode": "form",
                "res_id": production.id,
            }
        )
        if isinstance(res, dict) and res.get("tag") == "do_multi_print":
            res["params"]["anotherAction"] = action
            return res
        return action
