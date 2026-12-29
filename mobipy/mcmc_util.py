
import numpy as np
import pandas as pd
from io import BytesIO
import pypandoc
from docx import Document
from docx.oxml.ns import qn
from copy import deepcopy
from docx.oxml import OxmlElement


def make_cor_df(res, burn=0, use_params=None):
    """
    Makes a lower triangular Pearson's correlation matrix for a lmfit MCMC result object.

    res - a lmfit MCMC result object.
    burn - how many initial samples to discard (burn-in)
    use_params - only include the first use_params parameters in the matrix 
        (e.g. if you don't want to include distribution parameters, only model parameters)
    
    Returns: a pandas DataFrame with columns and row indexes named by the parameter names.
    """    
	chain = res.chain[burn:, :, :]
    ndim = res.chain.shape[-1]
    samples = chain.reshape((-1, ndim))

	names = list(res.var_names[:use_params])

	corr = pd.DataFrame(
		np.corrcoef(samples[:, :use_params], rowvar=False),
		index=names,
		columns=names,
	)

	# Keep only the values below the diagonal; everything else becomes NaN
	mask = np.tril(np.ones(corr.shape, dtype=bool), k=-1)
	corr_lower = corr.where(mask)
    
    return corr_lower
	#print(corr_lower.round(2).to_string(na_rep=''))
    
def latex_to_omml(latex_list):
    """
    Convert LaTeX strings to Word equation elements, in order.
    """

    md = '\n\n'.join(f"${s.strip().strip('$').strip()}$" for s in latex_list)
    docx_bytes = pypandoc.convert_text(md, 'docx', format='markdown', outputfile='-')
    eqs = list(Document(BytesIO(docx_bytes)).element.body.iter(qn('m:oMath')))
    if len(eqs) != len(latex_list):
        raise ValueError('Some LaTeX names could not be converted')
    return eqs

def shade_cell(cell, color):
    """
    Set a docx table cell's background to an HTML hex color, e.g. '#FFC7CE'.
    """
    color = color.lstrip('#')
    if len(color) == 3:  # short form, e.g. '#F00'
        color = ''.join(c * 2 for c in color)
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), color.upper())
    cell._tc.get_or_add_tcPr().append(shd)
    
def df_to_word(df, path, latex=None, fmt='{:.2f}', append=False, text=None, threshold=None, color='#f6c5ac'):
    """
    Export a correlation dataframe to a Table in a Word docx document.
    
    df - A correlation dataframe made with make_cor_df
    path - The output path, e.g. "correlation.docx"
    latex - Optional. A dict {parameter_name : latex} that will cause the function to create Word
        equations for the parameter names (for mathematical formatting).
    fmt - Floating point display format (default 2 decimals)
    append - Boolean. If true, append to the docx (if it exists) instead of overwriting it.
    text - Optional. Text to put in front of the Table.
    threshold - Optional. Shade cells with an absolute value higher than the threshold.
    color - The color to shade the cells exceeding the threshold.
    """
    
    latex = latex or {}
    equations = dict(zip(latex, latex_to_omml(latex.values()))) if latex else {}

    def write_title(cell, name):
        if name in equations:
            cell.paragraphs[0]._p.append(deepcopy(equations[name]))
        else:
            cell.text = str(name)

    doc = Document(path) if (not overwrite and os.path.exists(path)) else Document()

    # Documents made in Word may not contain this style yet
    if 'Table Grid' not in doc.styles:
        style = Document().styles['Table Grid'].element
        doc.styles.element.append(deepcopy(style))
        
    if text:
        doc.add_paragraph(text).paragraph_format.keep_with_next = True

    table = doc.add_table(rows=df.shape[0] + 1, cols=df.shape[1] + 1)
    table.style = 'Table Grid'

    for j, col in enumerate(df.columns, start=1):
        write_title(table.cell(0, j), col)

    for i, (idx, row) in enumerate(df.iterrows(), start=1):
        write_title(table.cell(i, 0), idx)
        for j, val in enumerate(row, start=1):
            if pd.isna(val):
                continue
            cell = table.cell(i, j)
            cell.text = fmt.format(val)
            if threshold is not None and abs(val) > threshold:
                shade_cell(cell, color)

    doc.add_paragraph()  # keeps consecutive tables from merging
    doc.save(path)
    
def clear_word(path):
    """
    Remove all body content from docx in path, if the file exists.
    """
    if not os.path.exists(path):
        return
    doc = Document(path)
    doc._body.clear_content()  # keeps page setup, styles, headers and footers
    doc.save(path)