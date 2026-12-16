"""Testes do agrupamento de linhas, com dados fictícios. Rodar: python test_word.py"""

from word import Linha, agrupar_fileiras, agrupar_paragrafos

linhas = [
    Linha("TÍTULO CENTRALIZADO", 200, 50, 400, 62),
    Linha("primeira linha de um parágrafo que chega", 100, 100, 500, 112),
    Linha("até a margem e continua", 70, 116, 300, 128),
    Linha("Outro parágrafo.", 70, 132, 180, 144),
    Linha("Assinatura B", 350, 300, 450, 312),
    Linha("Assinatura A", 80, 301, 180, 313),
]
fileiras = agrupar_fileiras(linhas)
assert [l.texto for l in fileiras[-1]] == ["Assinatura A", "Assinatura B"]
assert [len(p) for p in agrupar_paragrafos(fileiras, 70, 500)] == [1, 2, 1, 1]
preambulo = [
    Linha("bloco recuado, primeira linha que enche", 280, 50, 500, 62),
    Linha("segunda linha do mesmo bloco recuado aqui", 280, 64, 499, 76),
    Linha("fim do bloco.", 280, 78, 350, 90),
]
assert [len(p) for p in agrupar_paragrafos(agrupar_fileiras(preambulo), 70, 500)] == [3]
data = [Linha("Cidade,", 300, 10, 350, 22), Linha("1 de março", 356, 11, 430, 23)]
assert [l.texto for l in agrupar_fileiras(data)[0]] == ["Cidade, 1 de março"]
print("OK")
