# What Stampair measures

Suppose two frames on the left have times `[0, 4]`, and the right stream has only `[3]`. At ±3 ns both left frames have a neighbour. But only **one pair** can exist without reusing a frame. A nearest-neighbour hit rate answers a different question. Conversely, always choosing the closest unused frame can *lose* a feasible pair: with left `[2, 4]`, right `[0, 3]` and tolerance 2, choosing 3 for the first frame strands the second. Pairing 2→0 and 4→3 works.

## Why an offline diagnostic?

- The ROS 2 [message_filters documentation](https://docs.ros.org/en/rolling/p/message_filters/doc/index.html) describes online callbacks and synchronization policies. [Upstream issue 361](https://github.com/ros2/message_filters/issues/361) gives a concrete example of arrival order affecting an approximate synchronizer. Stampair is **not a fix for that issue**: it ignores arrival order across streams and rejects time reversals within each file.
- The trajectory evaluator evo's [`matching_time_indices`](https://github.com/MichaelGrupp/evo/blob/c85158d4d4bfd372d109a624a68292f2d63a3428/evo/core/sync.py) finds nearest time indices. That operation does not impose uniqueness on the selected indices of the second stream. This is a comparison of objectives, not a claim that evo's policy is wrong.
- Stampair instead answers: given the entire recording, what pairing count was **possible**, and how much slack was **necessary**? This is an engineering diagnostic built on an elementary matching algorithm, not a claim to have invented timestamp matching or exhausted the literature.

## Contract and proof

For ordered streams L and R, a witness is a sequence of index pairs `(i,j)` strictly increasing in both indices, with `abs(L[i] - R[j]) <= T`. Maximize its length. At the two unconsumed heads:

1. If a head is too early for the other, it is too early for every remaining item on that side. Discard it.
2. Otherwise pair the heads. An optimum cannot use both heads in separate pairs without crossing. If it uses either head, replace its first pair with the two heads; this leaves all later pairs valid. If it uses neither, prepending the heads contradicts optimality.

Induct on the remaining suffixes. This proves maximum count, **not minimum total or average residual**. The count is monotone in T, so binary search over integer nanoseconds gives the exact first feasible T. Pairing the first K items by index gives a finite feasible upper bound U whenever K is attainable. Matching takes O(n+m) time; the inverse query takes O((n+m)(1+log(U+1))) time. The CLI stores the inputs and at most min(n,m) index pairs; it does not construct a dense distance matrix.

## Interpretation limits

Matching timestamp labels cannot establish simultaneous physical exposure, estimate a clock offset, identify a dropped packet, or simulate a subscriber queue. Verify clock domain, event semantics and units first. Repeated textures, periodic signals, mismatched capture windows and unequal sample rates can all make a superficially attractive coverage score misleading. Crop to the intended window explicitly and choose the coverage denominator before comparing recordings. Use a physical timing or calibration reference if physical simultaneity is the question.
## Ambiguity audit

At a fixed inclusive tolerance, each eligible index pair `(left_index, right_index)` is an edge. An alignment is a chain whose indices increase **strictly on both sides**. Equal timestamps do not collapse distinct indices. The audit maximizes pair count only; it does not minimize residuals or score physical synchronization.

For an edge, let `F` be the longest chain ending there, `B` the longest chain starting there, and `L` the maximum chain length. The two chains concatenate at that edge, so `F + B - 1 <= L`. An edge occurs in an optimum exactly when equality holds: equality constructs an optimum, and membership in an optimum gives a prefix and suffix whose lengths sum to `L + 1`. In any optimum that contains the edge, it must be at position `F` (one-based). Otherwise a longer prefix or suffix could replace one of the two parts and exceed `L`.

Each optimum uses exactly one qualifying edge in each layer `F = 1` through `L`. A layer with only one qualifying edge forces that pair. If a layer has several, each occurs in an optimum, and the other edges in that layer cannot occur in that same optimum. Those pairs are optional, not necessarily interchangeable across layers. Eligible edges that occur in no optimum are counted in `candidate_edges` but not listed. `unique` is true exactly when there are no optional pairs; zero matches gives the unique empty alignment.

The audit counts eligible edges using a two-pointer scan of the sorted streams. It rejects a count above `--max-candidate-edges` (default 100,000; equality allowed) before processing individual edges. CLI refusal exits `2` with the exact count and budget, and creates neither a report nor witness/SVG files. Omit `--audit-ambiguity` to run the original matcher without the audit budget. The Python API, `stampair.ambiguity.audit_ambiguity`, raises `CandidateBudgetExceeded` and accepts empty sequences; the CSV reader still requires timestamp data in both files.

With `n` left timestamps, `m` right timestamps, and `E` eligible edges, the audit takes `O(n + m + E log(m + 1))` time and `O(n + m + E)` space. Forward and reverse passes use Fenwick prefix maxima, excluding the current right index from queries and delaying updates until the whole left-index row has been queried. This enforces strictness on both sides. The budget caps edge work and pair output, not input size or total RAM. Dense windows or duplicate runs can make `E` as large as `n × m`; use a tighter tolerance or raise the budget only if resources permit. The audit does not enumerate alignments or count their number.
