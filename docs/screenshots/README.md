# Dashboard walkthrough

[▶ Play the narrated walkthrough](https://neeraj829784.github.io/idor-check/) · [Download MP4](https://raw.githubusercontent.com/Neeraj829784/idor-check/main/docs/screenshots/walkthrough.mp4) · [Read the captions](demo.srt) · [Back to the project](../../README.md)

## Set up the comparison

Each simulated reader owns one private order. The dashboard pairs each owner with the two other readers. Adding a fourth reader gives nine comparisons. **Exit demo** restores the regular form and clears the permission checkbox.

![Orders demo with three owners and three order IDs](orders-setup.png)

## Review the same order in both modes

In the secure lab, Maya receives her own order and Noah receives a 403. Without the ownership check, both get the same private record. The captures show the status codes and hide the response previews.

### Secure lab

[![All six comparisons pass](clean-run.png)](clean-run.png)

### Vulnerable lab

[![All six comparisons flagged for review](findings-run.png)](findings-run.png)

## Check intended sharing

The third invoice is public. It passes in both modes because both readers are expected to see it. The first two invoices are private.

![Two synthetic accounts and three invoice cases with only the last marked public](invoices-setup.png)

### Secure lab

![Both private reads denied and the public invoice shared](invoices-secure.png)

### Vulnerable lab

![Two potential IDORs and one expected public read](invoices-vulnerable.png)
