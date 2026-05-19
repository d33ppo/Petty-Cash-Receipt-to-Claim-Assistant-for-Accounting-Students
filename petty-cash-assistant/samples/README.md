# Samples

Place receipt or petty cash voucher images in this folder for local testing.

The CLI demo can be run with:

```powershell
python -m demo_process samples/sample_receipt.jpg
```

If `samples/sample_receipt.jpg` does not exist, the script creates a synthetic sample receipt image for demonstration.

For stronger testing, add your own real receipt photos:

- clear, flat, well-lit image
- total amount visible
- date visible
- merchant/payee visible
- RM/MYR amount visible

Do not commit private or sensitive receipts to Git.

