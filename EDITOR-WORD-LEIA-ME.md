# Editor automático do Word — Sistema VOI

Na aba **Edição** há um botão **Editar Word automático**, tanto na barra da aba quanto no card de cada processo. O editor sobe o Word (.docx) que veio da regulação e o VOI devolve:

- o Word editado no modelo do cliente (Mobili, associações, Movimento ou Duplo), com o nome `EVENTO - EDITADA.docx`;
- a lista do que conferir: totais que não batem, chassi e ano, observações fora do padrão, veículo encurtado, Duplo e moto;
- os nomes de peças que foram alterados.

Quando um total ou subtotal do original não bate com a soma dos itens, o VOI usa a soma, marca o valor em amarelo e coloca um comentário no Word (autor "VOI").

## Como publicar (uma vez só)

1. No GitHub, abra o repositório **sistemavoi**, clique em **Add file → Upload files** e arraste estes itens da pasta:
   `api` (a pasta inteira), `index.html`, `vercel.json`, `requirements.txt` e este arquivo.
   Depois clique em **Commit changes**. O Vercel publica sozinho em 1 ou 2 minutos.
2. No Vercel, abra o projeto e vá em **Settings → Environment Variables**:
   - **Key:** `GEMINI_API_KEY`
   - **Value:** a sua chave do Google AI Studio
   - Marque **Production** e **Preview** e clique em **Save**.
3. Vá em **Deployments**, abra o menu ⋯ do último deploy e clique em **Redeploy**. Sem esse passo, a chave não vale.
4. Para testar, abra `https://SEU-SITE/api/editar-orcamento` no navegador. Deve aparecer:
   `{"ok": true, "ia_configurada": true}`.

Sem a chave, o editor funciona do mesmo jeito, só com as regras automáticas.

## O que vai para a IA

Vão só os nomes das peças, o modelo do veículo e o texto das observações. **Não vão** placa, chassi, número do evento, nome de associado nem de oficina; o servidor tira tudo isso antes de enviar. A resposta da IA só é aceita quando vem no formato certo. Se a IA falhar, o Word sai com as regras automáticas e um aviso na lista.

No plano gratuito do Gemini, o Google pode usar o que é enviado para melhorar os produtos dele. Por isso nenhum dado de associado é enviado. Se um dia for preciso mais garantia, basta ativar o faturamento na mesma conta do Google AI Studio; o código não muda.

## Onde ficam as regras

- `api/_orc/regras.py` — cliente pelo sufixo, cabeçalho, contas, observações, data
- `api/_orc/nomes.py` — abreviações e limpeza dos nomes das peças
- `api/_orc/montar.py` — preenche os modelos
- `api/_orc/modelos/` — os modelos Word (sem dados reais)
- `api/_orc/ia.py` — instruções enviadas ao Gemini

Variável opcional: `GEMINI_MODEL` (padrão `gemini-2.5-flash`).
