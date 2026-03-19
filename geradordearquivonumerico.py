import argparse
import random
import time


PRESETS = {
    "numero1": ("numero1.txt", 1_000_000),
    "numero2": ("numero2.txt", 10_000_000),
}


def gerar_arquivo(nome_arquivo, n_linhas):
    soma_total = 0

    with open(nome_arquivo, "w", encoding="utf-8") as arquivo:
        for _ in range(n_linhas):
            valor = random.choice([-1, 0, 1])
            soma_total += valor
            arquivo.write(f"{valor}\n")

    return soma_total


def main():
    parser = argparse.ArgumentParser(
        description="Gera um arquivo texto contendo valores -1, 0 e 1."
    )
    parser.add_argument(
        "--preset",
        choices=sorted(PRESETS),
        help="Usa o tamanho padrao da atividade para numero1 ou numero2.",
    )
    parser.add_argument(
        "-n",
        "--linhas",
        type=int,
        default=1_000_000,
        help="Quantidade de linhas do arquivo.",
    )
    parser.add_argument(
        "-o",
        "--arquivo",
        default="numero1.txt",
        help="Nome do arquivo de saida.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Semente opcional para reproducao do experimento.",
    )

    args = parser.parse_args()

    if args.preset:
        args.arquivo, args.linhas = PRESETS[args.preset]

    if args.seed is not None:
        random.seed(args.seed)

    inicio = time.perf_counter()
    soma_total = gerar_arquivo(args.arquivo, args.linhas)
    fim = time.perf_counter()

    print(f"Arquivo gerado: {args.arquivo}")
    print(f"Numero de linhas: {args.linhas}")
    print(f"Soma total dos valores: {soma_total}")
    print(f"Tempo de execucao: {fim - inicio:.6f} segundos")


if __name__ == "__main__":
    main()
