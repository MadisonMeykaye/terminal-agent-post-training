"""Use native Skycap UTF-8 offsets over the exact sampled token sequence."""


def raw_token_spans(node, content):
    """Return (sample token index, content byte start, content byte end), or None.

    Skycap's DecodeStream attributes a multi-token UTF-8 character to its
    completing token. Equal offsets form one inseparable character group;
    every token in that group receives the same byte interval. A group that
    crosses scaffold/sampled_start is excluded entirely.
    """
    text = node.get('decoded_text')
    offsets = node.get('text_byte_offsets')
    start, sampled_start, end = (node.get(k) for k in ('start', 'sampled_start', 'end'))
    if not isinstance(text, str) or not isinstance(content, str) or not isinstance(offsets, list):
        return None
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in (start, sampled_start, end)):
        return None
    if not 0 <= start <= sampled_start <= end or len(offsets) != end - start:
        return None
    try:
        data, visible = text.encode('utf-8'), content.encode('utf-8')
    except UnicodeError:
        return None
    if not offsets or offsets[0] != 0:
        return None
    boundaries = {0}
    cursor = 0
    for character in text:
        cursor += len(character.encode('utf-8'))
        boundaries.add(cursor)
    if any(not isinstance(v, int) or isinstance(v, bool) or v not in boundaries for v in offsets):
        return None
    if any(a > b for a, b in zip(offsets, offsets[1:])):
        return None
    first = sampled_start - start
    anchor = offsets[first] if first < len(offsets) else len(data)
    # Never search for the content in a later repetition or drop a prefix.
    if data[anchor:anchor + len(visible)] != visible:
        return None
    spans = []
    i = 0
    while i < len(offsets):
        j = i + 1
        while j < len(offsets) and offsets[j] == offsets[i]:
            j += 1
        left = offsets[i]
        right = offsets[j] if j < len(offsets) else len(data)
        if i >= first and right > left:
            spans.extend((start + k, left - anchor, right - anchor) for k in range(i, j))
        i = j
    return spans
