In case that the confirmation of the Stock Request results in an
immediate Purchase Order, the user will be able to display the PO's from
the Stock Request form view.

Changing the quantity of a confirmed purchase order line updates the
quantity allocated to its Stock Requests:

- When increasing it, the requests with a pending quantity are filled
  first, from the oldest to the newest. If the line was fully allocated,
  the last request takes the surplus.
- When decreasing it, the quantity that is not allocated is reduced first,
  and then the requests, from the newest to the oldest.
