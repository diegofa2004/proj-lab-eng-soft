# Revisão manual de conteúdo dos livros

Triagem realizada em 26/11/2026 sobre os 300 livros publicados e não bloqueados disponíveis no ambiente naquele momento. Os 300 EPUBs foram processados sem erro de leitura, o que não garante que todo o conteúdo de cada arquivo tenha sido extraído. Rascunhos e livros bloqueados não fazem parte deste levantamento.

- `fila-revisao-18-mais-2026-11-26.csv`: 122 livros com indícios que justificam atenção. Os 90 de prioridade A reúnem sinais mais numerosos nos textos, sinais nos metadados ou termos de violência física mais recorrentes. Os 32 de prioridade B têm menos ocorrências dos sinais considerados.
- `inventario-livros-triados-2026-11-26.csv`: os mesmos 300 livros, inclusive os 178 fora da fila priorizada. Não estar na fila **não** significa que um livro foi classificado como adequado para menores.

Abra a fila em um editor de planilhas usando UTF-8 e ponto e vírgula como separador. Para cada livro, preencha `classificacao_manual` com, por exemplo, `18+`, `não 18+` ou `indefinido` e registre a justificativa em `observacoes_da_revisao`. O campo `livro_no_livrusp` abre o livro na instalação local. A coluna `gutenberg` identifica a fonte quando disponível.

A triagem buscou termos em inglês associados a atividade sexual explícita, violência sexual, exploração sexual e violência física, tanto em título, sinopse, assuntos e gêneros quanto no texto extraído dos EPUBs. A prioridade considera presença e frequência desses termos; **não é probabilidade nem classificação etária**. Palavras podem aparecer em sentido figurado, clínico ou histórico, ou em prefácios e notas. Textos com conteúdo 18+ também podem não empregar nenhum termo procurado. Violência com menos de dez ocorrências dos termos procurados, sem sinais sexuais, ficou fora da fila priorizada. Os dados do Gutenberg importados podem estar incompletos.

Os arquivos são uma ferramenta de trabalho local: preencher a planilha **não altera o banco nem restringe acesso na plataforma**. Uma atualização de catálogo ou de EPUB posterior à data acima não é refletida automaticamente.
