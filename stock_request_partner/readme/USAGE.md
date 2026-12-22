\## Creation

- Go to 'Stock Requests / Stock Requests' and create a new Request.
- Indicate a partner, product, quantity and location.
- Press 'Confirm'.

In case that transfers are created, if the partner is set, it will be
propagated to the related transfers.

When an order with partner is confirmed, all its requests are grouped in a
single transfer per operation. If the order has no references, one with the
name of the order is created to group them; otherwise the ones of the order
are used.

As they have their own reference, these requests are not added to an open request
for quotation or manufacturing order of other orders when those are grouped by
reference.
