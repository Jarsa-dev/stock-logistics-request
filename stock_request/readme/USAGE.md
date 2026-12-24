\## Creation

- Go to 'Stock Requests / Stock Requests' and create a new Request.
- Indicate a product, quantity and location.
- Press 'Confirm'.

Upon confirmation the request will be evaluated using the procurement
rules for the selected location.

In case that transfers are created, the user will be able to access to
them from the button 'Transfers' available in the Stock Request.

If needed to group together the Transfers from multiple Stock Requests,
the user needs to set the same 'Reference' on them.

The 'Shipping Policy' of the request, by default the one of the company, is
applied to its transfers, including the receipts of the purchases created
from it. If a transfer serves several requests and any of them can be
received by parts, the transfer can be done by parts.

The policy can be changed manually on a transfer. If the Sales and Inventory
integration (sale_stock) is installed, standard Odoo resets the manual
changes when a backorder is created.

\## Cancel

When the user cancels a Stock Request, the related pending stock moves
will be also cancelled.
