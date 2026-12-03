# Case study: pairing KITTI Raw stereo timestamps

The official [KITTI Raw Data](https://www.cvlibs.net/datasets/kitti/raw_data.php)
archive for drive `2011_09_26_drive_0001_extract` provides real grayscale stereo
camera timestamps. This is the **unsynced, unrectified** extract, not the
processed `sync` archive or the KITTI Odometry benchmark. Pairing uses the
recorded timestamps, not frame indices.

## Reproduce

From the project directory, run the standard-library-only downloader in a
fresh temporary directory:

```sh
project_dir="$PWD"
run_dir=$(mktemp -d "${TMPDIR:-/tmp}/stampair-kitti.XXXXXXXX")
(cd "$run_dir" && python3 "$project_dir/examples/real/reproduce_kitti.py" .)
```

The files are `left.csv` and `right.csv`, each with the header `timestamp_ns`
and 114 records. The script uses `Decimal` to convert the fractional seconds
exactly, with a common origin of midnight on the recorded date. It makes no
timezone assumption and does not interpret these values as Unix time.

With `stampair` installed, run:

```sh
python -m stampair "$run_dir/left.csv" "$run_dir/right.csv" --tolerance-ns 1000000 --coverage 95
```

To run from the checkout without installing, prefix the command with
`PYTHONPATH="$project_dir"`.

## Measured results

The downloader and CLI ran from a temporary directory outside the checkout
on November 30, 2026. Pairing is maximum-cardinality, monotone, and one-to-one
with inclusive `abs(left_ns - right_ns) <= tolerance_ns`. As a cross-check,
an independent two-pointer matcher searched the sorted distinct absolute
timestamp differences for the first passing tolerance, and a separate
dynamic-programming matcher confirmed the counts below.

| Tolerance (ns) | Matched pairs | Share of shorter stream |
| ---: | ---: | ---: |
| 1,000,000 | 88 | 77.19% |
| 2,328,063 | 108 | 94.74% |
| 2,328,064 | 109 | 95.61% |

The coverage target is `ceil(0.95 × 114) = 109` pairs. The exact minimum is
**2,328,064 ns**: one nanosecond less falls short, and increasing the tolerance
cannot reduce the maximum pair count.

## Ambiguity replay

Run the audit on the same hash-verified CSVs from the repository root, setting
`data` to the output directory of `reproduce_kitti.py`:

```sh
for tolerance in 1000000 2328064; do
  python3 -m stampair "$data/left.csv" "$data/right.csv" \
    --tolerance-ns "$tolerance" --audit-ambiguity --json
done
```

| Inclusive tolerance (ns) | Maximum pairs | Candidate edges | Forced pairs | Optional pairs | Unique optimum |
| ---: | ---: | ---: | ---: | ---: | :--- |
| 1,000,000 | 88 | 88 | 88 | 0 | Yes |
| 2,328,064 | 109 | 109 | 109 | 0 | Yes |

At these two tolerances all eligible edges form a single chain, so every
eligible pair is forced. This does not establish that other tolerances or
streams yield unique alignments, or that these pairs are physically simultaneous.

## Provenance and limitations

- The [KITTI-hosted ZIP](https://s3.eu-central-1.amazonaws.com/avg-kitti/raw_data/2011_09_26_drive_0001/2011_09_26_drive_0001_extract.zip)
  is 696,833,348 bytes. Under `2011_09_26/2011_09_26_drive_0001_extract/`, the
  files are `image_00/timestamps.txt` (left) and `image_01/timestamps.txt`
  (right). Both ZIP members are stored uncompressed. The reproducer requests
  their inclusive byte ranges `686093–689512` and `49498561–49501980`, for a
  total of 6,840 response-body bytes. It requires the exact HTTP 206 ranges and
  verifies both member SHA-256 hashes before writing either CSV. It does not
  verify or download the full archive, and it does not fall back to a full GET.
- The [KITTI benchmark site](https://www.cvlibs.net/datasets/kitti/) credits
  Andreas Geiger, Philip Lenz, Christoph Stiller, and Raquel Urtasun in its
  citation for *Vision meets Robotics: The KITTI Dataset* (IJRR, 2013) and
  lists the datasets under CC BY-NC-SA 3.0. No source timestamp files, images,
  or derived CSVs are distributed here.
- This is one drive and one stereo rig. Coverage measures how many timestamp
  pairs can be formed under the specified rule, not whether individual pairs
  depict the same instant, whether the clocks are calibrated, or what tolerance
  other sequences or sensors need. No offset or drift correction was applied.
