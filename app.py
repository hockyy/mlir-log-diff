import re
import difflib
from flask import Flask, render_template, request, jsonify
from markupsafe import escape

app = Flask(__name__)

# Store uploaded file contents in memory
file_contents = {
    'left': None,
    'right': None
}


def parse_passes(content):
    """Parse log content and extract passes separated by IR Dump markers."""
    if not content:
        return []
    
    # Pattern to match IR Dump markers
    pattern = r'(// -{3,}// IR Dump [^\n]+)'
    
    # Split by the pattern, keeping the delimiters
    parts = re.split(pattern, content)
    
    passes = []
    current_title = None
    current_content = []
    
    for part in parts:
        if re.match(pattern, part):
            # If we have accumulated content, save the previous pass
            if current_title is not None:
                passes.append({
                    'title': current_title,
                    'content': ''.join(current_content).strip()
                })
            current_title = part.strip()
            current_content = []
        else:
            if current_title is not None:
                current_content.append(part)
            elif part.strip():
                # Content before the first marker
                passes.append({
                    'title': '(Preamble)',
                    'content': part.strip()
                })
    
    # Don't forget the last pass
    if current_title is not None:
        passes.append({
            'title': current_title,
            'content': ''.join(current_content).strip()
        })
    
    return passes


def extract_pass_name(title):
    """Extract a shorter pass name from the full title."""
    # Try to extract the pass name from patterns like:
    # // -----// IR Dump Before AppendTargetDeviceSpec (hacc-append-device-spec) //-----
    match = re.search(r'IR Dump (Before|After) ([^(]+)', title)
    if match:
        action = match.group(1)
        name = match.group(2).strip()
        return f"{action} {name}"
    return title[:50] + "..." if len(title) > 50 else title


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload_file():
    side = request.form.get('side')  # 'left' or 'right'
    
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    try:
        content = file.read().decode('utf-8', errors='replace')
        file_contents[side] = content
        
        passes = parse_passes(content)
        pass_list = [
            {
                'index': i,
                'name': extract_pass_name(p['title']),
                'title': p['title']
            }
            for i, p in enumerate(passes)
        ]
        
        return jsonify({
            'success': True,
            'filename': file.filename,
            'passes': pass_list,
            'count': len(passes)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/get_pass', methods=['GET'])
def get_pass():
    side = request.args.get('side')
    index = request.args.get('index', type=int)
    
    if side not in file_contents or file_contents[side] is None:
        return jsonify({'error': 'No file loaded for this side'}), 400
    
    passes = parse_passes(file_contents[side])
    
    if index < 0 or index >= len(passes):
        return jsonify({'error': 'Invalid pass index'}), 400
    
    return jsonify({
        'title': passes[index]['title'],
        'content': passes[index]['content']
    })


@app.route('/clear', methods=['POST'])
def clear_files():
    side = request.form.get('side')
    if side in file_contents:
        file_contents[side] = None
    return jsonify({'success': True})


@app.route('/diff', methods=['GET'])
def get_diff():
    """Compute diff between two passes."""
    left_index = request.args.get('left_index', type=int)
    right_index = request.args.get('right_index', type=int)
    
    if file_contents['left'] is None or file_contents['right'] is None:
        return jsonify({'error': 'Both files must be loaded'}), 400
    
    left_passes = parse_passes(file_contents['left'])
    right_passes = parse_passes(file_contents['right'])
    
    if left_index < 0 or left_index >= len(left_passes):
        return jsonify({'error': 'Invalid left pass index'}), 400
    if right_index < 0 or right_index >= len(right_passes):
        return jsonify({'error': 'Invalid right pass index'}), 400
    
    left_content = left_passes[left_index]['content']
    right_content = right_passes[right_index]['content']
    
    left_lines = left_content.splitlines(keepends=True)
    right_lines = right_content.splitlines(keepends=True)
    
    # Generate side-by-side diff data
    diff_result = compute_side_by_side_diff(left_lines, right_lines)
    
    return jsonify({
        'left_title': left_passes[left_index]['title'],
        'right_title': right_passes[right_index]['title'],
        'diff': diff_result
    })


def compute_side_by_side_diff(left_lines, right_lines):
    """Compute a side-by-side diff with line-level and character-level highlighting."""
    
    matcher = difflib.SequenceMatcher(None, left_lines, right_lines)
    
    left_result = []
    right_result = []
    
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == 'equal':
            for line in left_lines[i1:i2]:
                left_result.append({'type': 'equal', 'content': line.rstrip('\n\r')})
            for line in right_lines[j1:j2]:
                right_result.append({'type': 'equal', 'content': line.rstrip('\n\r')})
        
        elif tag == 'replace':
            # Lines changed - do character-level diff for each pair
            left_chunk = left_lines[i1:i2]
            right_chunk = right_lines[j1:j2]
            
            # Pair up lines for character-level diff
            max_len = max(len(left_chunk), len(right_chunk))
            for k in range(max_len):
                if k < len(left_chunk) and k < len(right_chunk):
                    # Both sides have a line - do inline diff
                    left_line = left_chunk[k].rstrip('\n\r')
                    right_line = right_chunk[k].rstrip('\n\r')
                    left_html, right_html = inline_diff(left_line, right_line)
                    left_result.append({'type': 'modified', 'content': left_html, 'html': True})
                    right_result.append({'type': 'modified', 'content': right_html, 'html': True})
                elif k < len(left_chunk):
                    # Only left side has line
                    left_result.append({'type': 'deleted', 'content': left_chunk[k].rstrip('\n\r')})
                    right_result.append({'type': 'empty', 'content': ''})
                else:
                    # Only right side has line
                    left_result.append({'type': 'empty', 'content': ''})
                    right_result.append({'type': 'added', 'content': right_chunk[k].rstrip('\n\r')})
        
        elif tag == 'delete':
            for line in left_lines[i1:i2]:
                left_result.append({'type': 'deleted', 'content': line.rstrip('\n\r')})
                right_result.append({'type': 'empty', 'content': ''})
        
        elif tag == 'insert':
            for line in right_lines[j1:j2]:
                left_result.append({'type': 'empty', 'content': ''})
                right_result.append({'type': 'added', 'content': line.rstrip('\n\r')})
    
    return {'left': left_result, 'right': right_result}


def inline_diff(left_line, right_line):
    """Generate character-level diff highlighting for two lines."""
    matcher = difflib.SequenceMatcher(None, left_line, right_line)
    
    left_parts = []
    right_parts = []
    
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        left_text = escape(left_line[i1:i2])
        right_text = escape(right_line[j1:j2])
        
        if tag == 'equal':
            left_parts.append(str(left_text))
            right_parts.append(str(right_text))
        elif tag == 'replace':
            left_parts.append(f'<span class="char-deleted">{left_text}</span>')
            right_parts.append(f'<span class="char-added">{right_text}</span>')
        elif tag == 'delete':
            left_parts.append(f'<span class="char-deleted">{left_text}</span>')
        elif tag == 'insert':
            right_parts.append(f'<span class="char-added">{right_text}</span>')
    
    return ''.join(left_parts), ''.join(right_parts)


if __name__ == '__main__':
    app.run(debug=True, port=5000)
