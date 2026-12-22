# Copyright 2026 Tecnativa - Carlos Dauden
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
{
    "name": "MRP Product and Lot Change",
    "summary": "Change the product or the lot/serial number of stock with a "
    "manufacturing order",
    "version": "18.0.1.0.0",
    "category": "Manufacturing/Manufacturing",
    "website": "https://github.com/OCA/manufacture",
    "author": "Tecnativa, Odoo Community Association (OCA)",
    "maintainers": ["carlosdauden"],
    "license": "AGPL-3",
    "depends": ["mrp_account"],
    "data": [
        "security/ir.model.access.csv",
        "wizards/mrp_product_change_views.xml",
    ],
}
