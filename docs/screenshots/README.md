# Dashboard screenshots

[Back to idor-check](../../README.md) · [Run the demo](../../README.md#quick-start)

These screenshots use the two bundled labs and synthetic accounts. Response previews are hidden. Select any screenshot to inspect it at full size.

## Orders

Each of the three owners has one private order. Each order has two other possible readers.

![Three simulated owners and three private orders](orders-setup.png)

### Ownership check enabled

All six comparisons pass. The first result shows Maya receiving her order and Noah being denied access.

![Secure orders lab with six passes and the first comparison expanded](clean-run.png)

### Ownership check missing

Both readers receive the same private order. All six comparisons are flagged.

![Orders lab with six potential IDORs and the first comparison expanded](findings-run.png)

## Invoices

The first two invoices are private. The **Public** checkbox on the third invoice tells the checker that sharing is expected.

![Two accounts and three invoices, with only invoice 3 marked public](invoices-setup.png)

### Ownership check enabled

The other reader cannot read either private invoice. Both accounts can still read the public invoice.

![All three invoice comparisons pass](invoices-secure.png)

### Ownership check missing

The two private invoices are now visible to the other account. The public invoice still passes.

![Invoice 1 and invoice 2 are flagged. Invoice 3 passes.](invoices-vulnerable.png)
