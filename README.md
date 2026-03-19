# Relatorio da Atividade 2 - Avaliar o desempenho da soma de valores em paralelo

**Disciplina:**  Programação Concorrente e Distribuída
**Aluno(s):** Felipe Santiago  
**Turma:**  ADS05.1
**Professor:**  Rafael
**Data:** 18/03/2026

---

# 1. Descricao do Problema

O programa implementado resolve o problema de somar todos os valores inteiros armazenados em um arquivo texto, com um numero por linha. Os valores presentes no arquivo sao `-1`, `0` e `1`.

Foram desenvolvidas duas solucoes:

* uma versao serial, que percorre o arquivo linha por linha e acumula a soma total;
* uma versao paralela, que divide o arquivo em blocos e calcula subtotais em paralelo com `multiprocessing`.

O objetivo do programa e comparar o tempo de execucao da abordagem serial com as configuracoes paralelas usando `2`, `4`, `8` e `12` workers.

O volume de dados usado nos testes foi:

* `numero1.txt` com `1.000.000` de linhas, utilizado na fase de desenvolvimento;
* `numero2.txt` com `10.000.000` de linhas, utilizado como base principal da analise.

O algoritmo possui complexidade de tempo aproximada `O(n)`, porque cada linha do arquivo precisa ser lida e interpretada ao menos uma vez.

O Desafio Final nao foi considerado nesta entrega.

---

# 2. Ambiente Experimental

Os experimentos foram executados no ambiente abaixo:

| Item                        | Descricao |
| --------------------------- | --------- |
| Processador                 | arm |
| Numero de nucleos           | 8 |
| Memoria RAM                 | 8GB |
| Sistema Operacional         | macOS  |
| Linguagem utilizada         | Python |
| Biblioteca de paralelizacao | multiprocessing |
| Compilador / Versao         | Python 3.9.6 |

---

# 3. Metodologia de Testes

O tempo de execucao foi medido com `time.perf_counter()`, por oferecer alta precisao para benchmarking. Para cada configuracao foram realizadas `3` execucoes, e o valor utilizado nas tabelas foi a media aritmetica dos tempos.

### Configuracoes testadas

* 1 thread/processo (versao serial)
* 2 threads/processos
* 4 threads/processos
* 8 threads/processos
* 12 threads/processos

### Procedimento experimental

* Executar a versao serial e registrar a soma de referencia.
* Executar a versao paralela nas configuracoes com 2, 4, 8 e 12 workers.
* Repetir cada configuracao 3 vezes.
* Calcular a media dos tempos.
* Calcular speedup e eficiencia com base no tempo serial medio.

O arquivo `numero1.txt` foi usado para validacao inicial da implementacao. O arquivo `numero2.txt` foi usado como base principal da analise, conforme o enunciado da atividade.

---

# 4. Resultados Experimentais

Tabela de tempos medios usando o arquivo `numero2.txt`.

| Nº Threads/Processos | Tempo de Execucao (s) |
| -------------------- | --------------------- |
| 1                    | 1.224533 |
| 2                    | 0.454107 |
| 4                    | 0.240369 |
| 8                    | 0.182103 |
| 12                   | 0.184337 |

---

# 5. Calculo de Speedup e Eficiencia

## Formulas Utilizadas

### Speedup

```text
Speedup(p) = T(1) / T(p)
```

Onde:

* **T(1)** = tempo da execucao serial
* **T(p)** = tempo com p threads/processos

### Eficiencia

```text
Eficiencia(p) = Speedup(p) / p
```

Onde:

* **p** = numero de threads ou processos

---

# 6. Tabela de Resultados

| Threads/Processos | Tempo (s) | Speedup | Eficiencia |
| ----------------- | --------- | ------- | ---------- |
| 1                 | 1.224533 | 1.0000 | 1.0000 |
| 2                 | 0.454107 | 2.6966 | 1.3483 |
| 4                 | 0.240369 | 5.0944 | 1.2736 |
| 8                 | 0.182103 | 6.7244 | 0.8406 |
| 12                | 0.184337 | 6.6429 | 0.5536 |

---

# 7. Grafico de Tempo de Execucao

![Grafico Tempo Execucao](tempo_execucao.png)

---

# 8. Grafico de Speedup

![Grafico Speedup](speedup.png)

---

# 9. Grafico de Eficiencia

![Grafico Eficiencia](eficiencia.png)

---

# 10. Analise dos Resultados

Os resultados mostram que a versao paralela trouxe ganho significativo de desempenho em relacao a versao serial. O melhor tempo medio observado foi com `8` workers, que executou o processamento em `0.182103 s`, contra `1.224533 s` da execucao serial. O speedup nao foi linear, mas cresceu de forma consistente ate `8` workers. Em `12` workers houve leve piora no tempo medio, indicando que o overhead adicional da paralelizacao passou a compensar menos do que o ganho obtido pela divisao do trabalho. A eficiencia com `8` workers foi `0.8406`, valor ainda bom para a carga analisada. Em `12` workers a eficiencia caiu para `0.5536`, mostrando perda de escalabilidade ao ultrapassar a faixa mais eficiente da maquina. Os valores de eficiencia acima de `1` nas configuracoes com `2` e `4` workers indicam comportamento superlinear no benchmark medido. Isso pode acontecer por efeitos de cache, leitura em blocos, aquecimento do sistema de arquivos e variacao entre repeticoes. Portanto, o resultado deve ser interpretado como uma medicao experimental do ambiente, e nao como ganho teorico perfeito. Como a maquina possui `8` nucleos logicos, a configuracao com `12` workers ja ultrapassa a quantidade de processamento logico disponivel. Isso ajuda a explicar a queda de eficiencia nessa configuracao.

Entre os fatores que influenciam o overhead da solucao paralela estao:

* criacao e sincronizacao dos processos;
* divisao do arquivo em blocos;
* agregacao dos subtotais ao final;
* competicao por leitura do mesmo arquivo;
* custo de coordenacao acima de certo numero de workers.

---

# 11. Conclusao

O paralelismo trouxe ganho relevante de desempenho para o arquivo `numero2.txt`. A melhor configuracao medida neste ambiente foi `8` workers, que apresentou o menor tempo medio de execucao e o melhor equilibrio entre speedup e eficiencia.

O programa escala bem ate `8` workers para a carga analisada, mas passa a perder eficiencia quando o numero de workers aumenta para `12`. Isso mostra que aumentar o paralelismo nem sempre melhora o desempenho de forma proporcional.

Como melhorias futuras, seria interessante:

* testar um numero maior de repeticoes para reduzir variacoes;
* comparar a abordagem com outras estrategias de particionamento;
* repetir os testes em ambiente com menos interferencia externa;
* avaliar o uso de NumPy instalado no ambiente para otimizar o parsing dos blocos.

---

## Arquivos da entrega

* [geradordearquivonumerico.py](/Users/felipefeu/Downloads/NumeroGigante/geradordearquivonumerico.py)
* [soma_valores_paralelo.py](/Users/felipefeu/Downloads/NumeroGigante/soma_valores_paralelo.py)
* [resultados_experimento.xlsx](/Users/felipefeu/Downloads/NumeroGigante/resultados_experimento.xlsx)
* [resultados_numero1.json](/Users/felipefeu/Downloads/NumeroGigante/resultados_numero1.json)
* [resultados_numero1.csv](/Users/felipefeu/Downloads/NumeroGigante/resultados_numero1.csv)
* [resultados_numero1.xlsx](/Users/felipefeu/Downloads/NumeroGigante/resultados_numero1.xlsx)
* [resultados_numero2.json](/Users/felipefeu/Downloads/NumeroGigante/resultados_numero2.json)
* [resultados_numero2.csv](/Users/felipefeu/Downloads/NumeroGigante/resultados_numero2.csv)
* [resultados_numero2.xlsx](/Users/felipefeu/Downloads/NumeroGigante/resultados_numero2.xlsx)
