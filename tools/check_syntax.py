import tokenize
from pathlib import Path
p = Path('main.py')
# QUICK HEURISTIC SCAN BEFORE TOKENIZE
try:
    text = p.read_text(encoding='utf-8')
    seq = []
    opens = []
    i = 0
    L = len(text)
    while i < L - 2:
        trio = text[i:i+3]
        if trio in ('"""', "'''"):
            line_no = text.count('\n', 0, i) + 1
            seq.append((trio, line_no, i))
            if opens and opens[-1][0] == trio:
                opens.pop()
                print(f"PAIR: {trio} closed at line {line_no}; stack depth {len(opens)}")
            else:
                opens.append((trio, line_no, i))
                print(f"OPEN: {trio} opened at line {line_no}; stack depth {len(opens)}")
            i += 3
            continue
        i += 1
    if opens:
        print('Heuristic: unmatched triple-quote sequences detected:')
        for trio, line_no, idx in opens:
            print(f"{trio} opened at line {line_no} (index {idx})")
    else:
        print('Heuristic: no unmatched triple-quote sequences found')
    print('\nSequence of triple-quote occurrences (first 50):')
    for trio, line_no, idx in seq[:50]:
        print(f"{trio} at line {line_no} (index {idx})")
except Exception as e:
    print('Heuristic pre-scan failed:', e)
try:
    print('\n--- Raw repr lines 13080-13130 ---')
    lines = text.splitlines()
    for i in range(13080-1, 13130):
        print(f"{i+1}: {repr(lines[i])}")
    print('--- End raw repr ---')
except Exception:
    pass
try:
    with p.open('rb') as f:
        gen = tokenize.tokenize(f.readline)
        tokens = []
        try:
            while True:
                tok = next(gen)
                tokens.append(tok)
        except StopIteration:
            pass
    print('No tokenize errors; file tokenized successfully.')
except Exception as e:
    print('Tokenize error:', type(e).__name__, e)
    try:
        import traceback
        traceback.print_exc()
    except Exception:
        pass
    # Try to show last tokens before error by re-running and collecting until TokenError
    try:
        with p.open('rb') as f:
            gen = tokenize.tokenize(f.readline)
            seen = []
            while True:
                try:
                    tok = next(gen)
                    seen.append(tok)
                    if len(seen) > 50:
                        seen.pop(0)
                except Exception as inner_e:
                    print('\nLast tokens before TokenError:')
                    for t in seen:
                        print(t)
                    print('\nInner exception:', type(inner_e).__name__, inner_e)
                    break
    except Exception:
        pass

# Attempt to compile to get SyntaxError details
try:
    source = p.read_text(encoding='utf-8')
    compile(source, str(p), 'exec')
    print('Compiled successfully')
except Exception as e:
    print('Compile error:', type(e).__name__, e)
    try:
        import traceback
        traceback.print_exc()
    except Exception:
        pass

# Print surrounding lines for manual inspection
try:
    lines = p.read_text(encoding='utf-8').splitlines()
    bad_line = 9855
    start = max(0, bad_line - 20)
    end = min(len(lines), bad_line + 5)
    print('\n--- File snippet around reported line ---')
    for i in range(start, end):
        prefix = '>' if (i+1) == bad_line else ' '
        print(f"{prefix} {i+1:5d}: {lines[i]}")
    print('--- End snippet ---')
    # show cumulative quote counts up to reported line
    text_up_to = '\n'.join(lines[:bad_line])
    print('\nQuote counts up to error line:')
    print('double_quote(" ):', text_up_to.count('"'))
    print("single_quote('\'):", text_up_to.count("'"))
except Exception as exc:
    print('Failed to print snippet:', exc)
# Print raw repr for lines around 9660 to inspect hidden characters
try:
    lines = p.read_text(encoding='utf-8').splitlines()
    print('\n--- Raw repr lines 9655-9668 ---')
    for i in range(9655-1, 9668):
        print(f"{i+1}: {repr(lines[i])}")
    print('--- End raw repr ---')
except Exception:
    pass

# Heuristic scan for unmatched triple-quotes
try:
    text = p.read_text(encoding='utf-8')
    opens = []
    i = 0
    L = len(text)
    seq = []
    while i < L - 2:
        trio = text[i:i+3]
        if trio in ('"""', "'''"):
            # find line number
            line_no = text.count('\n', 0, i) + 1
            seq.append((trio, line_no, i))
            if opens and opens[-1][0] == trio:
                opens.pop()
            else:
                opens.append((trio, line_no, i))
            i += 3
            continue
        i += 1
    if opens:
        print('\nUnmatched triple-quote sequences detected:')
        for trio, line_no, idx in opens:
            print(f"{trio} opened at line {line_no} (index {idx})")
    else:
        print('\nNo unmatched triple-quote sequences found by heuristic scan.')
except Exception as e:
    print('Heuristic scan failed:', e)
    try:
        print('\nSequence of triple-quote occurrences:')
        for trio, line_no, idx in seq:
            print(f"{trio} at line {line_no} (index {idx})")
    except Exception:
        pass
try:
    print('\nAll triple-quote occurrences:')
    for i, line in enumerate(text.splitlines(), start=1):
        if '"""' in line or "'''" in line:
            print(f"line {i}: {repr(line)}")
except Exception:
    pass
try:
    lines = p.read_text(encoding='utf-8').splitlines()
    print('\n--- Raw repr lines 9655-9668 ---')
    for i in range(9655-1, 9668):
        print(f"{i+1}: {repr(lines[i])}")
    print('--- End raw repr ---')
except Exception:
    pass
