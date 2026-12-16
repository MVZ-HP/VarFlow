"""Prepare the per-BAM merge VCFs emitted by panel_indel_call."""

import re
import shutil
import sys
from pathlib import Path


SITE_COLUMNS = "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO"
MERGE_FILENAME = re.compile(r"(?P<sample>[^\s]+)-pindel_hg(?:19|38)\.merge\.vcf")


def prepare_vcfs(source_dir, output_dir):
    vcfs = sorted(source_dir.glob("*.merge.vcf"))
    if not vcfs:
        raise SystemExit(f"No Pindel merge VCFs found in {source_dir}")

    output_dir.mkdir()
    for vcf in vcfs:
        with vcf.open(encoding="utf-8", newline="") as source, (
            output_dir / vcf.name
        ).open("w", encoding="utf-8", newline="") as output:
            for line in source:
                # The merge takes its header from the insertion VCF. An empty
                # insertion VCF has no FORMAT or sample column, even when the
                # deletion VCF contributes records with both columns.
                if line.rstrip("\r\n") == SITE_COLUMNS:
                    match = MERGE_FILENAME.fullmatch(vcf.name)
                    if not match:
                        raise SystemExit(f"Cannot determine the Pindel sample name from {vcf.name}")
                    sample = match["sample"]
                    line = f"{SITE_COLUMNS}\tFORMAT\t{sample}\n"
                    print(f"Restored the sample header in {vcf.name}")
                output.write(line)
                if not line.startswith("##"):
                    break
            shutil.copyfileobj(source, output)


if __name__ == "__main__":
    prepare_vcfs(Path(sys.argv[1]), Path(sys.argv[2]))
