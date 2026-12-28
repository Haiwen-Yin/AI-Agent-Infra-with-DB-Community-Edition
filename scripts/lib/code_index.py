"""Offline syntax facts for immutable source revisions. Never execute imported code."""
import ast
import heapq
from pathlib import PurePosixPath
import re

VERSION = 'syntax-5'
MAX_FACTS = 256
LANGUAGES = {'.py': 'python', '.ts': 'typescript', '.js': 'javascript', '.sql': 'sql'}


def _python(text, emit):
    class Visitor(ast.NodeVisitor):
        scope = ''

        def define(self, node):
            parent = self.scope
            emit('definition', node.name, node.lineno, parent, end=node.end_lineno)
            self.scope = (parent + '.' + node.name).strip('.')
            for base in getattr(node, 'bases', ()):
                emit('inherits', ast.unparse(base), base.lineno, self.scope)
            self.generic_visit(node)
            self.scope = parent

        visit_ClassDef = visit_FunctionDef = visit_AsyncFunctionDef = define

        def visit_ImportFrom(self, node):
            for item in node.names:
                emit('import', item.asname or item.name, node.lineno, self.scope,
                     module='.' * node.level + (node.module or ''), original=item.name)

        def visit_Import(self, node):
            for item in node.names:
                emit('module', item.asname or item.name.split('.')[0], node.lineno,
                     self.scope, module=item.name)

        def visit_Constant(self, node):
            if isinstance(node.value, str) and re.search(r'\b(?:select|update|insert|delete|alter|create)\b', node.value, re.I):
                def sql_fact(kind, name, line, scope, **attrs):
                    emit(kind, name, node.lineno, self.scope, **attrs)
                _sql(node.value, sql_fact)

        def visit_JoinedStr(self, node):
            if any(isinstance(value, ast.Constant) and re.search(r'\b(?:from|update|insert|table)\b', str(value.value), re.I)
                   for value in node.values):
                emit('sql', '?', node.lineno, self.scope, dynamic=True, precision='LEXICAL')

        def visit_Call(self, node):
            static = isinstance(node.func, ast.Name)
            name = node.func.id if static else ast.unparse(node.func)
            dynamic = not static and not (isinstance(node.func, ast.Attribute)
                                           and isinstance(node.func.value, ast.Name))
            emit('call', name, node.lineno, self.scope,
                 dynamic=dynamic or name in {'getattr', 'eval', 'exec', '__import__'})
            if name.split('.')[-1] in {'execute', 'execute_query', 'executemany'} and node.args and not isinstance(node.args[0], (ast.Constant, ast.JoinedStr)):
                emit('sql', '?', node.lineno, self.scope, dynamic=True, precision='LEXICAL')
            # A direct callee is already represented by its call edge.
            if not static:
                self.visit(node.func)
            for child in (*node.args, *node.keywords):
                self.visit(child)

        def visit_Name(self, node):
            if isinstance(node.ctx, ast.Load):
                emit('reference', node.id, node.lineno, self.scope)

    Visitor().visit(ast.parse(text))


def _mask(match):
    return re.sub(r'[^\n]', ' ', match.group())


def _script(text, emit):
    # Deliberately limited to lexical evidence. Never assert runtime dispatch.
    code = re.sub(r'''//[^\n]*|/\*.*?(?:\*/|$)|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\x60(?:\\.|[^\x60])*\x60''',
                  _mask, text, flags=re.S)
    owner = ''
    level = 0
    for number, line in enumerate(code.splitlines(), 1):
        declarations = set()
        declared = re.search(r'\b(?:class|interface)\s+([\w$]+)[^{]*\{', line)
        if level==0 and declared:
            owner = declared.group(1)
        if owner and (level == 1 or (level == 0 and declared)):
            offset = declared.end() if level == 0 else 0
            while offset < len(line):
                method = re.match(r'\s*(?:(?:public|private|protected|async|static|readonly)\s+)*([\w$]+)\s*\(',
                                  line[offset:])
                if not method:
                    break
                declarations.add(offset + method.start(1))
                separator = re.search(r'[;{}]', line[offset:])
                body = separator is not None and separator.group() == '{'
                emit('method', method.group(1), number, owner, precision='LEXICAL',
                     declaration='body' if body else 'signature')
                if not separator or separator.group() != ';':
                    break
                offset += separator.end()
        for match in re.finditer(r'\b(function|class|interface|type|const|let|extends|implements)\s+([\w$]+)', line):
            kind, name = match.groups()
            declarations.add(match.start(2))
            relation = kind if kind in {'extends', 'implements'} else 'definition'
            emit(relation, name, number, owner if relation!='definition' else '', declaration=kind, precision='LEXICAL')
        for match in re.finditer(r'([\w$]+(?:\.[\w$]+)*)\s*\(', line):
            name = match.group(1)
            if match.start() not in declarations and name not in {'if', 'while', 'for', 'catch', 'switch'}:
                emit('call', name, number, owner, dynamic=True, precision='LEXICAL')
        level = max(0, level + line.count('{') - line.count('}'))
        if not level:
            owner = ''


def _sql(text, emit):
    code = re.sub(r"--[^\n]*|/\*.*?(?:\*/|$)|'(?:''|[^'])*'", _mask, text, flags=re.S)
    for match in re.finditer(r'\b(execute(?:\s+immediate)?|from|join|update|insert\s+into|alter\s+table|create\s+table|references|drop\s+table)\b(?:\s+(?:if\s+(?:not\s+)?exists\s+)?([\w.]+))?', code, re.I):
        operation, table = match.groups()
        dynamic = operation.lower().startswith('execute') or not table
        emit('sql', '?' if dynamic else table.lower(), code.count('\n', 0, match.start()) + 1,
             '', operation=operation.upper(), dynamic=dynamic, precision='LEXICAL')


def extract(path, text):
    language = LANGUAGES.get(PurePosixPath(path).suffix.lower())
    retained = []
    sequence = 0
    result = dict(parser=VERSION, language=language, incomplete=False)

    def emit(kind, name, line, scope, **attributes):
        nonlocal sequence
        if max(len(name), len(scope)) > 256:
            result['incomplete'] = True
            return
        # A large function near the top must not consume the entire file's
        # index before later definitions are visited. Break ties by first use.
        priority = (3 if kind == 'definition' and not scope else
                    2 if kind in {'definition', 'method', 'import', 'module'} else
                    0 if kind == 'reference' else 1)
        sequence += 1
        if len(retained) == MAX_FACTS:
            result['incomplete'] = True
            if priority <= retained[0][0]:
                return
        attributes.setdefault('precision', 'SYNTAX')
        fact = dict(kind=kind, name=name, line=line, scope=scope, **attributes)
        entry = (priority, -sequence, fact)
        if len(retained) == MAX_FACTS:
            heapq.heapreplace(retained, entry)
        else:
            heapq.heappush(retained, entry)

    if not language:
        result['incomplete'] = True
    else:
        try:
            {'python': _python, 'typescript': _script, 'javascript': _script, 'sql': _sql}[language](text, emit)
        except (SyntaxError, ValueError, RecursionError):
            retained.clear()
            result['incomplete'] = True
    result['facts'] = [entry[2] for entry in sorted(retained, key=lambda entry: -entry[1])]
    return result
