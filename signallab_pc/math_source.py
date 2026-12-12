"""Small shared lexical normalization; scientific notation stays a NUMBER token."""
import io
import tokenize


def split_coefficients(value):
    """Split scalar expressions only at top-level list delimiters."""
    parts=[];start=0;depth=0
    for index,char in enumerate(value):
        if char in '([{':depth+=1
        elif char in ')]}':depth=max(0,depth-1)
        elif char in ',;' and depth==0:parts.append(value[start:index].strip());start=index+1
    parts.append(value[start:].strip());return parts


def normalize(source):
    source=source.strip().replace('π','pi').replace('−','-').replace('^','**')
    try:
        tokens=list(tokenize.generate_tokens(io.StringIO(source).readline))
    except tokenize.TokenError as error:
        raise SyntaxError('La expresión está incompleta. Revisá paréntesis, operadores y comillas.') from error
    out=[];previous=None
    for token in tokens:
        if previous is not None and previous.type==tokenize.NUMBER and (token.type==tokenize.NAME and token.string not in ('and','or','not','if','else') or token.string=='('):
            out.append((tokenize.OP,'*'))
        out.append((token.type,token.string))
        if token.type not in (tokenize.NL,tokenize.NEWLINE,tokenize.ENDMARKER):previous=token
    return tokenize.untokenize(out)
