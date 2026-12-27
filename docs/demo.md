# Demonstration

Offline refund suite — one trial per task

```text
agent-reliability --suite refund-v1 --trials 1
Observed baseline 50.94%; recovery 92.45%
53 tasks per policy; synthetic simulator
```

[MP4 walkthrough](demo.mp4) · [Measured source](../docs/refund-v1-results.md). 53 tasks × 5 trials per policy; synthetic scripted-policy benchmark.

Synthetic evaluation harness; no real payments or IAM integrations; not a reliability guarantee.

Silent, edited text walkthrough; not a continuous screen capture. Training walkthroughs use committed reports rather than rerunning PyTorch in the current environment.
