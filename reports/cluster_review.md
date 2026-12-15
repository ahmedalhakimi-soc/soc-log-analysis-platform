# Manual Cluster Review

Review date: 2026-12-15
Samples reviewed: 20
Samples per cluster: 5

## Cluster 0
- Verdict: Not useful
- Reason: Mixed event types grouped mainly by UDP
  protocol and low repetition.

## Cluster 1
- Verdict: Not useful
- Reason: Mixed event types grouped mainly by TCP
  protocol and low repetition.

## Cluster 2
- Verdict: Useful
- Reason: Consistent grouping of repeated failed
  authentication attempts.

## Cluster 3
- Verdict: Useful
- Reason: Groups suspicious events with high
  repetition, despite different event types.

## Limitations
The review is based on five samples per cluster.
Cluster IDs do not represent event classes.