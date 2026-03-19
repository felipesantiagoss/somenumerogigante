import argparse
import csv
from datetime import datetime
import importlib
import json
import math
import multiprocessing as mp
import os
import platform
import struct
import time
import zlib
import zipfile
from xml.sax.saxutils import escape


_NUMPY = None
WORKERS_PADRAO = (1, 2, 4, 8, 12)


def carregar_numpy():
    global _NUMPY

    if _NUMPY is False:
        return None
    if _NUMPY is None:
        try:
            _NUMPY = importlib.import_module("numpy")
        except Exception:
            _NUMPY = False
    return _NUMPY if _NUMPY is not False else None


def normalizar_workers(texto):
    itens = [item.strip() for item in str(texto).split(",") if item.strip()]
    return tuple(sorted({int(item) for item in itens}))


def somar_serial(caminho_arquivo):
    total = 0
    with open(caminho_arquivo, "r", encoding="utf-8") as arquivo:
        for linha in arquivo:
            total += int(linha)
    return total


def ajustar_blocos(caminho_arquivo, n_workers):
    tamanho = os.path.getsize(caminho_arquivo)
    tamanho_bloco = math.ceil(tamanho / n_workers)
    blocos = []

    with open(caminho_arquivo, "rb") as arquivo:
        inicio = 0
        for indice in range(n_workers):
            fim = tamanho if indice == n_workers - 1 else min((indice + 1) * tamanho_bloco, tamanho)
            if fim < tamanho:
                arquivo.seek(fim)
                arquivo.readline()
                fim = arquivo.tell()
            blocos.append((inicio, fim))
            inicio = fim

    return blocos


def somar_bloco(tarefa):
    caminho_arquivo, inicio, fim = tarefa

    with open(caminho_arquivo, "rb") as arquivo:
        arquivo.seek(inicio)
        dados = arquivo.read(fim - inicio)

    if not dados:
        return 0

    numpy = carregar_numpy()
    if numpy is not None:
        vetor = numpy.fromstring(dados.decode("ascii"), dtype=numpy.int8, sep="\n")
        return int(vetor.sum())

    return sum(int(item) for item in dados.splitlines())


def somar_paralelo(caminho_arquivo, n_workers):
    blocos = ajustar_blocos(caminho_arquivo, n_workers)
    tarefas = [(caminho_arquivo, inicio, fim) for inicio, fim in blocos]

    metodos = mp.get_all_start_methods()
    contexto = mp.get_context("fork") if "fork" in metodos else mp.get_context()

    with contexto.Pool(processes=n_workers) as pool:
        subtotais = pool.map(somar_bloco, tarefas)

    return sum(subtotais)


def medir_tempo(funcao, *args):
    inicio = time.perf_counter()
    resultado = funcao(*args)
    fim = time.perf_counter()
    return resultado, fim - inicio


def coletar_ambiente():
    return {
        "python": platform.python_version(),
        "sistema": platform.system(),
        "release": platform.release(),
        "arquitetura": platform.machine(),
        "cpu": platform.processor() or "Nao identificado",
        "nucleos_logicos": os.cpu_count(),
        "memoria_ram": "Nao identificada automaticamente",
        "biblioteca_paralelizacao": "multiprocessing",
        "numpy_disponivel": carregar_numpy() is not None,
        "executado_em": datetime.now().isoformat(timespec="seconds"),
    }


def executar_benchmark(caminho_arquivo, repeticoes=5, workers=WORKERS_PADRAO):
    resultados = {}
    soma_referencia = None
    workers = tuple(sorted(workers))

    for quantidade in workers:
        tempos = []
        for _ in range(repeticoes):
            if quantidade == 1:
                soma, tempo_gasto = medir_tempo(somar_serial, caminho_arquivo)
            else:
                soma, tempo_gasto = medir_tempo(somar_paralelo, caminho_arquivo, quantidade)

            if soma_referencia is None:
                soma_referencia = soma
            elif soma != soma_referencia:
                raise ValueError(
                    f"Resultado inconsistente em {quantidade} workers: {soma} != {soma_referencia}"
                )

            tempos.append(tempo_gasto)

        media = sum(tempos) / len(tempos)
        resultados[str(quantidade)] = {
            "workers": quantidade,
            "tempos": tempos,
            "media": media,
            "soma": soma_referencia,
        }

    tempo_serial = resultados["1"]["media"]
    for item in resultados.values():
        item["speedup"] = tempo_serial / item["media"]
        item["eficiencia"] = item["speedup"] / item["workers"]

    return {
        "arquivo": caminho_arquivo,
        "repeticoes": repeticoes,
        "workers_testados": list(workers),
        "soma_validada": soma_referencia,
        "ambiente": coletar_ambiente(),
        "resultados": resultados,
    }


def linhas_tabela(dados):
    linhas = []
    for chave in sorted(dados["resultados"], key=int):
        item = dados["resultados"][chave]
        linhas.append(
            {
                "workers": item["workers"],
                "tempo_medio_s": item["media"],
                "speedup": item["speedup"],
                "eficiencia": item["eficiencia"],
                "soma": item["soma"],
                "tempos": item["tempos"],
            }
        )
    return linhas


def imprimir_resultados(dados):
    print(f"Arquivo analisado: {dados['arquivo']}")
    print(f"Repeticoes por configuracao: {dados['repeticoes']}")
    print(f"Soma validada: {dados['soma_validada']}")
    print("-" * 72)
    print(f"{'Workers':>8} | {'Tempo medio (s)':>15} | {'Speedup':>10} | {'Eficiencia':>10}")
    print("-" * 72)
    for linha in linhas_tabela(dados):
        print(
            f"{linha['workers']:>8} | "
            f"{linha['tempo_medio_s']:>15.6f} | "
            f"{linha['speedup']:>10.4f} | "
            f"{linha['eficiencia']:>10.4f}"
        )


def salvar_json(dados, caminho_saida):
    with open(caminho_saida, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, indent=2, ensure_ascii=False)


def salvar_csv(dados, caminho_saida):
    with open(caminho_saida, "w", newline="", encoding="utf-8") as arquivo:
        writer = csv.writer(arquivo)
        writer.writerow(["workers", "tempo_medio_s", "speedup", "eficiencia", "soma", "tempos_s"])
        for linha in linhas_tabela(dados):
            writer.writerow(
                [
                    linha["workers"],
                    f"{linha['tempo_medio_s']:.6f}",
                    f"{linha['speedup']:.6f}",
                    f"{linha['eficiencia']:.6f}",
                    linha["soma"],
                    ";".join(f"{tempo:.6f}" for tempo in linha["tempos"]),
                ]
            )


def _png_chunk(tipo, dados):
    return (
        struct.pack(">I", len(dados))
        + tipo
        + dados
        + struct.pack(">I", zlib.crc32(tipo + dados) & 0xFFFFFFFF)
    )


def _salvar_png(pixels, largura, altura, caminho_saida):
    linhas = []
    for y in range(altura):
        linha = bytearray([0])
        for x in range(largura):
            linha.extend(pixels[y][x])
        linhas.append(bytes(linha))

    conteudo = zlib.compress(b"".join(linhas), level=9)
    cabecalho = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)

    with open(caminho_saida, "wb") as arquivo:
        arquivo.write(b"\x89PNG\r\n\x1a\n")
        arquivo.write(_png_chunk(b"IHDR", cabecalho))
        arquivo.write(_png_chunk(b"IDAT", conteudo))
        arquivo.write(_png_chunk(b"IEND", b""))


def _criar_tela(largura, altura, cor):
    return [[list(cor) for _ in range(largura)] for _ in range(altura)]


def _ponto(pixels, x, y, cor):
    altura = len(pixels)
    largura = len(pixels[0])
    if 0 <= x < largura and 0 <= y < altura:
        pixels[y][x] = list(cor)


def _linha(pixels, x1, y1, x2, y2, cor):
    dx = abs(x2 - x1)
    dy = -abs(y2 - y1)
    sx = 1 if x1 < x2 else -1
    sy = 1 if y1 < y2 else -1
    erro = dx + dy

    while True:
        _ponto(pixels, x1, y1, cor)
        if x1 == x2 and y1 == y2:
            break
        erro2 = 2 * erro
        if erro2 >= dy:
            erro += dy
            x1 += sx
        if erro2 <= dx:
            erro += dx
            y1 += sy


def gerar_grafico_png(x, y, caminho_saida, cor_linha, cor_fundo=(255, 255, 255)):
    largura = 900
    altura = 540
    margem_esquerda = 80
    margem_direita = 40
    margem_superior = 40
    margem_inferior = 60
    cor_eixo = (60, 60, 60)
    cor_grade = (220, 220, 220)
    cor_ponto = (20, 20, 20)

    pixels = _criar_tela(largura, altura, cor_fundo)

    x_min = min(x)
    x_max = max(x)
    y_min = min(0.0, min(y))
    y_max = max(y)
    if y_max == y_min:
        y_max = y_min + 1.0

    plot_x1 = margem_esquerda
    plot_x2 = largura - margem_direita
    plot_y1 = margem_superior
    plot_y2 = altura - margem_inferior

    for divisor in range(6):
        y_grade = plot_y1 + int((plot_y2 - plot_y1) * divisor / 5)
        _linha(pixels, plot_x1, y_grade, plot_x2, y_grade, cor_grade)

    _linha(pixels, plot_x1, plot_y2, plot_x2, plot_y2, cor_eixo)
    _linha(pixels, plot_x1, plot_y1, plot_x1, plot_y2, cor_eixo)

    pontos = []
    for indice, valor_x in enumerate(x):
        if x_max == x_min:
            px = (plot_x1 + plot_x2) // 2
        else:
            px = plot_x1 + int((valor_x - x_min) * (plot_x2 - plot_x1) / (x_max - x_min))

        py = plot_y2 - int((y[indice] - y_min) * (plot_y2 - plot_y1) / (y_max - y_min))
        pontos.append((px, py))

    for indice in range(len(pontos) - 1):
        _linha(
            pixels,
            pontos[indice][0],
            pontos[indice][1],
            pontos[indice + 1][0],
            pontos[indice + 1][1],
            cor_linha,
        )

    for px, py in pontos:
        for delta_x in range(-3, 4):
            for delta_y in range(-3, 4):
                _ponto(pixels, px + delta_x, py + delta_y, cor_ponto)

    _salvar_png(pixels, largura, altura, caminho_saida)


def gerar_graficos(dados, diretorio_saida):
    os.makedirs(diretorio_saida, exist_ok=True)

    linhas = linhas_tabela(dados)
    eixo_x = [linha["workers"] for linha in linhas]
    tempos = [linha["tempo_medio_s"] for linha in linhas]
    speedups = [linha["speedup"] for linha in linhas]
    eficiencias = [linha["eficiencia"] for linha in linhas]

    gerar_grafico_png(eixo_x, tempos, os.path.join(diretorio_saida, "tempo_execucao.png"), (31, 119, 180))
    gerar_grafico_png(eixo_x, speedups, os.path.join(diretorio_saida, "speedup.png"), (214, 39, 40))
    gerar_grafico_png(eixo_x, eficiencias, os.path.join(diretorio_saida, "eficiencia.png"), (44, 160, 44))


def _xml_celula_texto(referencia, valor):
    return f'<c r="{referencia}" t="inlineStr"><is><t>{escape(str(valor))}</t></is></c>'


def _xml_celula_numero(referencia, valor):
    return f'<c r="{referencia}"><v>{valor}</v></c>'


def _serie_xml(nome, intervalo_categoria, intervalo_valor, cor, indice):
    return f"""
      <c:ser>
        <c:idx val="{indice}"/>
        <c:order val="{indice}"/>
        <c:tx><c:v>{escape(nome)}</c:v></c:tx>
        <c:spPr>
          <a:ln w="28575">
            <a:solidFill><a:srgbClr val="{cor}"/></a:solidFill>
          </a:ln>
        </c:spPr>
        <c:cat><c:numRef><c:f>{intervalo_categoria}</c:f></c:numRef></c:cat>
        <c:val><c:numRef><c:f>{intervalo_valor}</c:f></c:numRef></c:val>
        <c:smooth val="0"/>
      </c:ser>
    """.strip()


def _chart_xml(titulo, eixo_y, series_xml):
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <c:chart>
    <c:autoTitleDeleted val="0"/>
    <c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>{escape(titulo)}</a:t></a:r></a:p></c:rich></c:tx></c:title>
    <c:plotArea>
      <c:layout/>
      <c:lineChart>
        <c:grouping val="standard"/>
        {series_xml}
        <c:axId val="48650112"/>
        <c:axId val="48672768"/>
      </c:lineChart>
      <c:catAx>
        <c:axId val="48650112"/>
        <c:scaling><c:orientation val="minMax"/></c:scaling>
        <c:axPos val="b"/>
        <c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>Workers</a:t></a:r></a:p></c:rich></c:tx></c:title>
        <c:tickLblPos val="nextTo"/>
        <c:crossAx val="48672768"/>
        <c:crosses val="autoZero"/>
      </c:catAx>
      <c:valAx>
        <c:axId val="48672768"/>
        <c:scaling><c:orientation val="minMax"/></c:scaling>
        <c:axPos val="l"/>
        <c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>{escape(eixo_y)}</a:t></a:r></a:p></c:rich></c:tx></c:title>
        <c:numFmt formatCode="0.0000" sourceLinked="0"/>
        <c:tickLblPos val="nextTo"/>
        <c:crossAx val="48650112"/>
        <c:crosses val="autoZero"/>
        <c:crossBetween val="between"/>
      </c:valAx>
    </c:plotArea>
    <c:legend><c:legendPos val="r"/><c:layout/></c:legend>
    <c:plotVisOnly val="1"/>
  </c:chart>
</c:chartSpace>
"""


def salvar_excel(dados, caminho_saida, nome_planilha="Resultados"):
    linhas = linhas_tabela(dados)
    ultima_linha = len(linhas) + 1

    intervalo_categoria = f"'{nome_planilha}'!$A$2:$A${ultima_linha}"
    intervalo_tempo = f"'{nome_planilha}'!$B$2:$B${ultima_linha}"
    intervalo_speedup = f"'{nome_planilha}'!$C$2:$C${ultima_linha}"
    intervalo_ideal = f"'{nome_planilha}'!$D$2:$D${ultima_linha}"
    intervalo_eficiencia = f"'{nome_planilha}'!$E$2:$E${ultima_linha}"

    linhas_xml = ['<row r="1">']
    cabecalhos = ["Workers", "Tempo Medio (s)", "Speedup", "Speedup Ideal", "Eficiencia", "Soma"]
    colunas = ["A", "B", "C", "D", "E", "F"]
    for coluna, texto in zip(colunas, cabecalhos):
        linhas_xml.append(_xml_celula_texto(f"{coluna}1", texto))
    linhas_xml.append("</row>")

    for indice, linha in enumerate(linhas, start=2):
        linhas_xml.append(f'<row r="{indice}">')
        linhas_xml.append(_xml_celula_numero(f"A{indice}", linha["workers"]))
        linhas_xml.append(_xml_celula_numero(f"B{indice}", f"{linha['tempo_medio_s']:.6f}"))
        linhas_xml.append(_xml_celula_numero(f"C{indice}", f"{linha['speedup']:.6f}"))
        linhas_xml.append(_xml_celula_numero(f"D{indice}", linha["workers"]))
        linhas_xml.append(_xml_celula_numero(f"E{indice}", f"{linha['eficiencia']:.6f}"))
        linhas_xml.append(_xml_celula_numero(f"F{indice}", linha["soma"]))
        linhas_xml.append("</row>")

    sheet_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <dimension ref="A1:F{ultima_linha}"/>
  <sheetViews><sheetView workbookViewId="0"/></sheetViews>
  <sheetFormatPr defaultRowHeight="15"/>
  <cols>
    <col min="1" max="1" width="12" customWidth="1"/>
    <col min="2" max="5" width="16" customWidth="1"/>
    <col min="6" max="6" width="12" customWidth="1"/>
  </cols>
  <sheetData>{''.join(linhas_xml)}</sheetData>
  <drawing r:id="rId1"/>
</worksheet>
"""

    chart_tempo = _chart_xml(
        "Tempo de Execucao",
        "Tempo (s)",
        _serie_xml("Tempo Medio", intervalo_categoria, intervalo_tempo, "1F77B4", 0),
    )
    chart_speedup = _chart_xml(
        "Speedup",
        "Speedup",
        "\n".join(
            [
                _serie_xml("Speedup Medido", intervalo_categoria, intervalo_speedup, "D62728", 0),
                _serie_xml("Speedup Ideal", intervalo_categoria, intervalo_ideal, "7F7F7F", 1),
            ]
        ),
    )
    chart_eficiencia = _chart_xml(
        "Eficiencia",
        "Eficiencia",
        _serie_xml("Eficiencia", intervalo_categoria, intervalo_eficiencia, "2CA02C", 0),
    )

    drawing_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <xdr:twoCellAnchor>
    <xdr:from><xdr:col>7</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>1</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>
    <xdr:to><xdr:col>16</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>16</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>
    <xdr:graphicFrame macro="">
      <xdr:nvGraphicFramePr><xdr:cNvPr id="2" name="Grafico Tempo"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>
      <xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>
      <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:id="rId1"/></a:graphicData></a:graphic>
    </xdr:graphicFrame>
    <xdr:clientData/>
  </xdr:twoCellAnchor>
  <xdr:twoCellAnchor>
    <xdr:from><xdr:col>7</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>18</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>
    <xdr:to><xdr:col>16</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>33</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>
    <xdr:graphicFrame macro="">
      <xdr:nvGraphicFramePr><xdr:cNvPr id="3" name="Grafico Speedup"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>
      <xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>
      <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:id="rId2"/></a:graphicData></a:graphic>
    </xdr:graphicFrame>
    <xdr:clientData/>
  </xdr:twoCellAnchor>
  <xdr:twoCellAnchor>
    <xdr:from><xdr:col>7</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>35</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>
    <xdr:to><xdr:col>16</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>50</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>
    <xdr:graphicFrame macro="">
      <xdr:nvGraphicFramePr><xdr:cNvPr id="4" name="Grafico Eficiencia"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>
      <xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>
      <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:id="rId3"/></a:graphicData></a:graphic>
    </xdr:graphicFrame>
    <xdr:clientData/>
  </xdr:twoCellAnchor>
</xdr:wsDr>
"""

    with zipfile.ZipFile(caminho_saida, "w", compression=zipfile.ZIP_DEFLATED) as arquivo_zip:
        arquivo_zip.writestr(
            "[Content_Types].xml",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
  <Override PartName="/xl/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/drawings/drawing1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>
  <Override PartName="/xl/charts/chart1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>
  <Override PartName="/xl/charts/chart2.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>
  <Override PartName="/xl/charts/chart3.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>
</Types>
""",
        )
        arquivo_zip.writestr(
            "_rels/.rels",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>
""",
        )
        arquivo_zip.writestr(
            "docProps/app.xml",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">
  <Application>Python</Application>
</Properties>
""",
        )
        arquivo_zip.writestr(
            "docProps/core.xml",
            f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:title>Resultados do experimento</dc:title>
  <dc:creator>Felipe Santiago</dc:creator>
  <cp:lastModifiedBy>Felipe Santiago</cp:lastModifiedBy>
  <dcterms:created xsi:type="dcterms:W3CDTF">{datetime.utcnow().isoformat()}Z</dcterms:created>
</cp:coreProperties>
""",
        )
        arquivo_zip.writestr(
            "xl/workbook.xml",
            f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets><sheet name="{escape(nome_planilha)}" sheetId="1" r:id="rId1"/></sheets>
</workbook>
""",
        )
        arquivo_zip.writestr(
            "xl/_rels/workbook.xml.rels",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>
</Relationships>
""",
        )
        arquivo_zip.writestr(
            "xl/styles.xml",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>
  <fills count="1"><fill><patternFill patternType="none"/></fill></fills>
  <borders count="1"><border/></borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>
  <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>
""",
        )
        arquivo_zip.writestr(
            "xl/theme/theme1.xml",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Office Theme">
  <a:themeElements>
    <a:clrScheme name="Office">
      <a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>
      <a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>
      <a:dk2><a:srgbClr val="1F497D"/></a:dk2>
      <a:lt2><a:srgbClr val="EEECE1"/></a:lt2>
      <a:accent1><a:srgbClr val="4F81BD"/></a:accent1>
      <a:accent2><a:srgbClr val="C0504D"/></a:accent2>
      <a:accent3><a:srgbClr val="9BBB59"/></a:accent3>
      <a:accent4><a:srgbClr val="8064A2"/></a:accent4>
      <a:accent5><a:srgbClr val="4BACC6"/></a:accent5>
      <a:accent6><a:srgbClr val="F79646"/></a:accent6>
    </a:clrScheme>
    <a:fontScheme name="Office"><a:majorFont/><a:minorFont/></a:fontScheme>
    <a:fmtScheme name="Office"><a:fillStyleLst/><a:lnStyleLst/><a:effectStyleLst/><a:bgFillStyleLst/></a:fmtScheme>
  </a:themeElements>
</a:theme>
""",
        )
        arquivo_zip.writestr("xl/worksheets/sheet1.xml", sheet_xml)
        arquivo_zip.writestr(
            "xl/worksheets/_rels/sheet1.xml.rels",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing" Target="../drawings/drawing1.xml"/>
</Relationships>
""",
        )
        arquivo_zip.writestr("xl/drawings/drawing1.xml", drawing_xml)
        arquivo_zip.writestr(
            "xl/drawings/_rels/drawing1.xml.rels",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart2.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart3.xml"/>
</Relationships>
""",
        )
        arquivo_zip.writestr("xl/charts/chart1.xml", chart_tempo)
        arquivo_zip.writestr("xl/charts/chart2.xml", chart_speedup)
        arquivo_zip.writestr("xl/charts/chart3.xml", chart_eficiencia)


def main():
    parser = argparse.ArgumentParser(
        description="Executa a soma serial e paralela com medicao de tempo."
    )
    parser.add_argument(
        "-a",
        "--arquivo",
        required=True,
        help="Arquivo de entrada contendo um numero por linha.",
    )
    parser.add_argument(
        "-r",
        "--repeticoes",
        type=int,
        default=5,
        help="Quantidade de execucoes por configuracao.",
    )
    parser.add_argument(
        "-w",
        "--workers",
        default="1,2,4,8,12",
        help="Lista de configuracoes separadas por virgula. Ex.: 1,2,4,8,12",
    )
    parser.add_argument(
        "--json",
        default=None,
        help="Salva os resultados completos em JSON.",
    )
    parser.add_argument(
        "--csv",
        default=None,
        help="Salva a tabela resumida em CSV.",
    )
    parser.add_argument(
        "--xlsx",
        default=None,
        help="Salva a planilha Excel com tabela e graficos.",
    )
    parser.add_argument(
        "--graficos-dir",
        default=None,
        help="Diretorio para salvar os graficos PNG.",
    )

    args = parser.parse_args()
    workers = normalizar_workers(args.workers)
    dados = executar_benchmark(args.arquivo, repeticoes=args.repeticoes, workers=workers)

    imprimir_resultados(dados)

    if args.json:
        salvar_json(dados, args.json)
    if args.csv:
        salvar_csv(dados, args.csv)
    if args.xlsx:
        salvar_excel(dados, args.xlsx)
    if args.graficos_dir:
        gerar_graficos(dados, args.graficos_dir)


if __name__ == "__main__":
    main()
