- The cost is carried only to products with FIFO or average costing, as Odoo does for
  any manufacturing order: a product with standard cost keeps its standard price and the
  extra unit cost is ignored. With FIFO, the value consumed is that of the oldest stock
  of the product, not the purchase cost of the lot/serial number changed.
- Consigned stock (with an owner) can not be changed: it is not valued, and the new
  product would become the company's.
- With expiration dates, an expired lot can not be changed: Odoo does not reserve it, so
  the wizard says that there is no quantity available.
- Odoo does not let a manufacturing order produce a serial number already produced by
  another order for the same product, so changing a serial number back and forth
  (product A to B, back to A and to B again) is refused on the third change.
- The new lot/serial number is created with its name and product only: the other data of
  the current lot (internal reference, dates, notes) is not copied.
- Undoing a change with an unbuild order gives back the original lot/serial number at
  the value it was consumed at, but takes the new one out at the average cost of the new
  product, not at the value it got: the average cost of the new product can move.
