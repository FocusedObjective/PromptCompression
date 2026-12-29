"""Shared plain-text rendering for the compressor and benchmark pages."""

COMPARISON_CSS = """
    .comparison-text {
      white-space: pre-wrap;
      overflow-wrap: anywhere;
      tab-size: 4;
      font: 13px/1.6 ui-monospace, SFMono-Regular, Consolas, monospace;
    }

    .template-definition, .record-exception {
      border-radius: 3px;
      background: #d9f4e6;
      color: #145838;
      font-weight: 650;
    }

    .record-exception {
      background: #fff0c8;
      color: #804300;
    }
"""

COMPARISON_JS = r"""
    // Keep every character selectable, including line breaks and tab separators.
    // Highlight only template definitions and the two synthetic example exceptions.
    function showComparisonText(node, text, templates) {
      node.textContent = "";
      node.scrollTop = node.scrollLeft = 0;
      let cursor = 0;
      if (templates) {
        const highlights = /^@\d+ ".*"$|^Invoice run for account \d+ returned status 503 after [\d.]+ ms$|^Access decision: denied$/gm;
        for (const match of text.matchAll(highlights)) {
          const mark = document.createElement("mark");
          mark.className = match[0].startsWith("@") ? "template-definition" : "record-exception";
          mark.textContent = match[0];
          node.appendChild(document.createTextNode(text.slice(cursor, match.index)));
          node.appendChild(mark);
          cursor = match.index + match[0].length;
        }
      }
      node.appendChild(document.createTextNode(text.slice(cursor)));
    }
"""
