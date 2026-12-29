
import numpy as np
import pandas as pd
from io import BytesIO
import os
import pypandoc
from copy import deepcopy
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt


def make_cor_df(res, burn=0, use_params=None):
    """
    Makes a lower triangular Pearson's correlation matrix for a lmfit MCMC result object.

    res - a lmfit MCMC result object.
    burn - how many initial samples to discard (burn-in)
    use_params - only include the first use_params parameters in the matrix 
        (e.g. if you don't want to include distribution parameters, only model parameters)
    
    Returns: a pandas DataFrame with columns and row indexes named by the parameter names.
        The first parameter is only in the columns and the last one only in the rows, since
        the first row and last column have no values below the diagonal.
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
    
    # Drop the first row and last column, which are always empty
    return corr_lower.iloc[1:, :-1].copy()
    
def latex_to_omml(latex_list):
    """
    Helper function for df_to_word.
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
    Helper function for df_to_word.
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
    
def hide_borders(cell, sides):
    """
    Helper function for df_to_word.
    Remove the borders on the given sides ('top', 'left', 'bottom', 'right').
    """
    borders = OxmlElement('w:tcBorders')
    for side in ('top', 'left', 'bottom', 'right'):  # Word requires this order
        if side in sides:
            el = OxmlElement(f'w:{side}')
            el.set(qn('w:val'), 'nil')
            borders.append(el)
    cell._tc.get_or_add_tcPr().append(borders)
    
def df_to_word(df, path, latex=None, fmt='{:.2f}', append=False, text=None,
               threshold=None, color='#f6c5ac', font_size=None):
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
    font_size - Optional. Text size in the Table, in points.
    """

    latex = latex or {}
    equations = dict(zip(latex, latex_to_omml(latex.values()))) if latex else {}

    def write_title(cell, name):
        if name in equations:
            cell.paragraphs[0]._p.append(deepcopy(equations[name]))
        else:
            cell.text = str(name)

    doc = Document(path) if (append and os.path.exists(path)) else Document()

    # Documents made in Word may not contain this style yet
    if 'Table Grid' not in doc.styles:
        style = Document().styles['Table Grid'].element
        doc.styles.element.append(deepcopy(style))

    if text:
        doc.add_paragraph(text).paragraph_format.keep_with_next = True

    n_rows, n_cols = df.shape
    table = doc.add_table(rows=n_rows + 1, cols=n_cols + 1)
    table.style = 'Table Grid'

    # Row names in the first column, column names in the last row
    for i, (idx, row) in enumerate(df.iterrows()):
        write_title(table.cell(i, 0), idx)
        for j, val in enumerate(row, start=1):
            if pd.isna(val):
                continue
            cell = table.cell(i, j)
            cell.text = fmt.format(val)
            if threshold is not None and abs(val) > threshold:
                shade_cell(cell, color)

    for j, col in enumerate(df.columns, start=1):
        write_title(table.cell(n_rows, j), col)

    # Hide the border between neighboring cells that are both empty
    empty = np.zeros((n_rows + 1, n_cols + 1), dtype=bool)
    empty[:n_rows, 1:] = df.isna()
    empty[n_rows, 0] = True  # the corner cell

    def is_empty(i, j):
        if not (0 <= i <= n_rows and 0 <= j <= n_cols):
            return True  # treat outside the table as empty
        return empty[i, j]

    for i, j in np.argwhere(empty):
        neighbors = {'top': (i - 1, j), 'left': (i, j - 1),
                     'bottom': (i + 1, j), 'right': (i, j + 1)}
        sides = [side for side, pos in neighbors.items() if is_empty(*pos)]
        if sides:
            hide_borders(table.cell(i, j), sides)

    # Set the size through a paragraph style, so that it also applies to equations
    if font_size is not None:
        style_name = f'Table Text {font_size}pt'
        if style_name not in doc.styles:
            doc.styles.add_style(style_name, WD_STYLE_TYPE.PARAGRAPH).font.size = Pt(font_size)
        for row in table.rows:
            for cell in row.cells:
                cell.paragraphs[0].style = style_name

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