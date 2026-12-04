"""Ejecuta una notebook .ipynb sin Jupyter (stdout, última expresión y figuras matplotlib).
Uso: python tools/run_notebook.py entrada.ipynb salida.ipynb  (desde la raíz del proyecto)."""
import ast, base64, contextlib, io, json, sys, traceback
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def run(src, dst):
    import os
    dst = os.path.abspath(dst)
    nb = json.load(open(src, encoding="utf-8"))
    ns = {"__name__": "__main__"}
    count = 0
    pd.set_option("display.max_columns", 40); pd.set_option("display.width", 200)
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        count += 1
        code = "".join(cell["source"])
        outputs, buf = [], io.StringIO()
        # Las líneas que empiezan con "!" (comandos de Colab) no se ejecutan aquí
        code_py = "\n".join((l[: len(l) - len(l.lstrip())] + "pass") if l.lstrip().startswith(("!", "%")) else l
                            for l in code.splitlines())
        result = None
        try:
            tree = ast.parse(code_py)
            last = tree.body[-1] if tree.body and isinstance(tree.body[-1], ast.Expr) else None
            body = tree.body[:-1] if last else tree.body
            with contextlib.redirect_stdout(buf):
                exec(compile(ast.Module(body, []), "<celda>", "exec"), ns)
                if last:
                    result = eval(compile(ast.Expression(last.value), "<celda>", "eval"), ns)
        except Exception:
            buf.write(traceback.format_exc())
            print(f"ERROR en celda {count}:\n{buf.getvalue()}", file=sys.stderr)
            raise
        if buf.getvalue():
            outputs.append({"output_type": "stream", "name": "stdout", "text": buf.getvalue()})
        for num in plt.get_fignums():
            fig = plt.figure(num); b = io.BytesIO(); fig.savefig(b, format="png", dpi=100, bbox_inches="tight")
            outputs.append({"output_type": "display_data", "metadata": {},
                            "data": {"image/png": base64.b64encode(b.getvalue()).decode(), "text/plain": "<Figure>"}})
        plt.close("all")
        if result is not None:
            if isinstance(result, matplotlib.figure.Figure):
                pass
            elif isinstance(result, (pd.DataFrame, pd.Series)):
                frame = result.to_frame() if isinstance(result, pd.Series) else result
                outputs.append({"output_type": "execute_result", "execution_count": count, "metadata": {},
                                "data": {"text/html": frame.head(60).to_html(max_rows=60),
                                         "text/plain": frame.head(60).to_string()}})
            else:
                outputs.append({"output_type": "execute_result", "execution_count": count, "metadata": {},
                                "data": {"text/plain": repr(result)}})
        cell["outputs"], cell["execution_count"] = outputs, count
    json.dump(nb, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"OK: {count} celdas ejecutadas -> {dst}")


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2])
