This module adds a _Change Product or Lot/Serial Number_ wizard that changes the
product, the lot/serial number or both of some stock in one step, with a manufacturing
order that consumes the stock chosen and produces the new one. For instance:

- A unit comes back from an official repair centre with a new main board, so with a new
  serial number (IMEI), and it is still the same model.
- A new unit becomes a refurbished product and keeps its serial number.

The manufacturing order links the old lot/serial number with the new one, so the
traceability report and the lot screens lead from one to the other in both directions.
Its component is the stock chosen, also when it is the same product as the one produced,
which the manufacturing order form does not allow. When the new product uses FIFO or
average costing, it gets the cost of the stock consumed (through `mrp_account`), plus an
optional extra unit cost, e.g. the cost of the repair.
