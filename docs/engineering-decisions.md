# DocFind engineering decisions

## Store locations and raw text together

Each indexed row has a human-readable location and separate raw, normalized text and file-name columns. FTS5 external content needs both indexed columns on the source table for rebuild. Three triggers handle insert, update and delete, including cascading document removal. A rebuild test exercises the full sequence.

## Preserve identifiers and rank the body first

Chinese indexing uses jieba search segmentation plus overlapping bigrams. Queries can use adjacent bigrams. Latin identifiers have a separator-preserving token and searchable parts. Raw text drives the preview. Repeating a workbook name on every cell distorted broad queries. BM25 weights of 1.0 for body and 0.2 for file name restored the designated result for “register” at rank three. Exact SHA-256 groups are computed from visible documents only. Similarity clustering is outside v1.

## Enforce visibility before counting

The same SQL predicate covers search, counts, inventory and location lookup. Directory matching respects slash boundaries. A matching deny takes precedence, then the longest allow. Missing grants produce no rows. A role supplied by the demo client cannot establish identity in production.

## Make OCR errors inspectable

Short PDF pages with an embedded image are rasterized at 200 DPI. Stored block dimensions map detector coordinates to the displayed image. Native text uses PyMuPDF rectangles. On the clean receipt fixture, lost spaces caused 32 character errors and 64 word errors. Spacing recovery uses visible gaps only on unspaced ASCII lines with matching glyph counts. The stored engine version includes this layout rule. See [the benchmark](../README.md#measured-search-quality).
