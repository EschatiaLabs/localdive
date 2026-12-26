<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../brand/svg/localdive-logo-on-dark.svg">
    <img src="../brand/svg/localdive-logo-on-light.svg" alt="localdive" width="260">
  </picture>
</p>

<h1 align="center">Parla con il tuo computer. Esegue il compito.</h1>

<p align="center">
  <b>L'alternativa n. 1 completamente locale, gratuita e open source a OpenAI Skydive.</b><br>
  localdive ascolta, risponde, indica e clicca con modelli che girano sul tuo Mac, Windows o Linux.
</p>

<!-- mcp-name: io.github.EschatiaLabs/localdive -->
<p align="center">
  <a href="https://www.npmjs.com/package/localdive"><img alt="versione npm" src="https://img.shields.io/npm/v/localdive?style=flat-square&logo=npm&label=npm&color=176B58"></a>
  <a href="../../LICENSE"><img alt="Licenza: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-14231E?style=flat-square"></a>
  <a href="https://github.com/EschatiaLabs/localdive/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/EschatiaLabs/localdive/ci.yml?branch=main&style=flat-square&label=CI"></a>
  <img alt="macOS, Windows e Linux" src="https://img.shields.io/badge/macOS%20%7C%20Windows%20%7C%20Linux-14231E?style=flat-square">
  <img alt="Python 3.11, 3.12 e 3.13" src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-14231E?style=flat-square">
  <a href="https://github.com/EschatiaLabs/localdive"><img alt="Stelle su GitHub" src="https://img.shields.io/github/stars/EschatiaLabs/localdive?style=flat-square&logo=github&color=8A6D3B"></a>
  <a href="https://github.com/EschatiaLabs/localdive/discussions"><img alt="Discussioni" src="https://img.shields.io/badge/Discussions-14231E?style=flat-square"></a>
  <a href="https://github.com/EschatiaLabs/localdive/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22"><img alt="Issue per iniziare" src="https://img.shields.io/github/issues/EschatiaLabs/localdive/good%20first%20issue?style=flat-square&label=good%20first%20issues&color=176B58"></a>
  <a href="https://github.com/EschatiaLabs/localdive/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22help%20wanted%22"><img alt="Issue in cerca di aiuto" src="https://img.shields.io/github/issues/EschatiaLabs/localdive/help%20wanted?style=flat-square&label=help%20wanted&color=14231E"></a>
</p>

<p align="center">
  <a href="#install"><img alt="Installa" src="https://img.shields.io/badge/Install-176B58?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgd2lkdGg9IjI0IiBoZWlnaHQ9IjI0Ij48ZyBmaWxsPSJub25lIiBzdHJva2U9IiNmZmZmZmYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIgc3Ryb2tlLXdpZHRoPSIyIj48cGF0aCBkPSJNMTIgMjJWMTIiLz48cGF0aCBkPSJtMTYgMTcgMiAyIDQtNCIvPjxwYXRoIGQ9Ik0yMSAxMS4xMjdWOGEyIDIgMCAwIDAtMS0xLjczbC03LTRhMiAyIDAgMCAwLTIgMGwtNyA0QTIgMiAwIDAgMCAzIDh2OGEyIDIgMCAwIDAgMSAxLjcyOWw3IDRhMiAyIDAgMCAwIDIgLjAwMWwxLjMyLS43NTMiLz48cGF0aCBkPSJNMy4yOSA3IDEyIDEybDguNzEtNSIvPjxwYXRoIGQ9Im03LjUgNC4yNyA4Ljk5NyA1LjE0OCIvPjwvZz48L3N2Zz4%3D&logoColor=white"></a>
  <a href="https://localdive.info/?utm_source=github&utm_medium=readme&utm_campaign=localdive-repo&utm_content=demo-badge#demo-title"><img alt="Demo" src="https://img.shields.io/badge/Demo-176B58?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgd2lkdGg9IjI0IiBoZWlnaHQ9IjI0Ij48cGF0aCBmaWxsPSJub25lIiBzdHJva2U9IiNmZmZmZmYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIgc3Ryb2tlLXdpZHRoPSIyIiBkPSJNNSA1YTIgMiAwIDAgMSAzLjAwOC0xLjcyOGwxMS45OTcgNi45OThhMiAyIDAgMCAxIC4wMDMgMy40NThsLTEyIDdBMiAyIDAgMCAxIDUgMTl6Ii8%2BPC9zdmc%2B&logoColor=white"></a>
  <a href="#documentation"><img alt="Documentazione" src="https://img.shields.io/badge/Docs-14231E?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgd2lkdGg9IjI0IiBoZWlnaHQ9IjI0Ij48cGF0aCBmaWxsPSJub25lIiBzdHJva2U9IiNmZmZmZmYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIgc3Ryb2tlLXdpZHRoPSIyIiBkPSJNMTIgNXYxNm04LjAwMS0yQTIgMiAwIDAgMCAyMiAxN1Y1YTIgMiAwIDAgMC0xLjk5OS0yTDE2IDMuMDAyQTUgNSAwIDAgMCAxMiA1YTUgNSAwIDAgMC00LTJINGEyIDIgMCAwIDAtMiAydjEyYTIgMiAwIDAgMCAxLjk5OSAySDhhNSA1IDAgMCAxIDQgMmE1IDUgMCAwIDEgNC0yeiIvPjwvc3ZnPg%3D%3D&logoColor=white"></a>
  <a href="https://localdive.info/?utm_source=github&utm_medium=readme&utm_campaign=localdive-repo&utm_content=website-badge"><img alt="Sito web" src="https://img.shields.io/badge/Website-14231E?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgd2lkdGg9IjI0IiBoZWlnaHQ9IjI0Ij48ZyBmaWxsPSJub25lIiBzdHJva2U9IiNmZmZmZmYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIgc3Ryb2tlLXdpZHRoPSIyIj48Y2lyY2xlIGN4PSIxMiIgY3k9IjEyIiByPSIxMCIvPjxwYXRoIGQ9Ik0xMiAyYTE0LjUgMTQuNSAwIDAgMCAwIDIwYTE0LjUgMTQuNSAwIDAgMCAwLTIwTTIgMTJoMjAiLz48L2c%2BPC9zdmc%2B&logoColor=white"></a>
  <a href="https://www.npmjs.com/package/localdive"><img alt="npm" src="https://img.shields.io/badge/npm-14231E?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgd2lkdGg9IjI0IiBoZWlnaHQ9IjI0Ij48ZyBmaWxsPSJub25lIiBzdHJva2U9IiNmZmZmZmYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIgc3Ryb2tlLXdpZHRoPSIyIj48cGF0aCBkPSJNMTEgMjEuNzNhMiAyIDAgMCAwIDIgMGw3LTRBMiAyIDAgMCAwIDIxIDE2VjhhMiAyIDAgMCAwLTEtMS43M2wtNy00YTIgMiAwIDAgMC0yIDBsLTcgNEEyIDIgMCAwIDAgMyA4djhhMiAyIDAgMCAwIDEgMS43M3oiLz48cGF0aCBkPSJNMTIgMjJWMTIiLz48cG9seWxpbmUgcG9pbnRzPSIzLjI5IDcgMTIgMTIgMjAuNzEgNyIvPjxwYXRoIGQ9Im03LjUgNC4yNyA5IDUuMTUiLz48L2c%2BPC9zdmc%2B&logoColor=white"></a>
  <a href="https://registry.modelcontextprotocol.io/?q=io.github.EschatiaLabs/localdive"><img alt="MCP Registry" src="https://img.shields.io/badge/MCP%20Registry-14231E?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgd2lkdGg9IjI0IiBoZWlnaHQ9IjI0Ij48ZyBmaWxsPSJub25lIiBzdHJva2U9IiNmZmZmZmYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIgc3Ryb2tlLXdpZHRoPSIyIj48cmVjdCB3aWR0aD0iMjAiIGhlaWdodD0iOCIgeD0iMiIgeT0iMiIgcng9IjIiIHJ5PSIyIi8%2BPHJlY3Qgd2lkdGg9IjIwIiBoZWlnaHQ9IjgiIHg9IjIiIHk9IjE0IiByeD0iMiIgcnk9IjIiLz48cGF0aCBkPSJNNiA2aC4wMU02IDE4aC4wMSIvPjwvZz48L3N2Zz4%3D&logoColor=white"></a>
</p>

<a id="demo"></a>

<p align="center">
  <a href="https://localdive.info/media/localdive-demo-v5-en.mp4">
    <img src="https://raw.githubusercontent.com/EschatiaLabs/localdive/media/demo/v5/en.webp" alt="demo dell'interfaccia reale di localdive con una risposta interrotta, un cambio di tema, input digitato e mute" width="1200">
  </a>
</p>
<p align="center"><sub>Interfaccia reale, sessione con script.</sub></p>

<div align="center">
<details>
<summary><b>Guarda la demo di 30 secondi con audio</b></summary>

https://github.com/user-attachments/assets/b92372a7-d7c9-4b97-8861-c4478f78353d

</details>
</div>

Avvialo una volta e parla. Resta pronto in background e continua ad ascoltare mentre pensa, risponde e lavora. Collega Claude, Cursor, Codex, Hermes Agent o un altro client MCP e quell'agente ottiene strumenti locali per schermo, input e voce.

<a id="contributors"></a>
<p align="center">
  <a href="https://github.com/mertkayacs"><img src="https://github.com/mertkayacs.png?size=64" width="48" height="48" alt="mertkayacs"></a>
  <a href="https://github.com/Tretboot"><img src="https://github.com/Tretboot.png?size=64" width="48" height="48" alt="Tretboot"></a>
  <a href="https://github.com/luckey8031"><img src="https://github.com/luckey8031.png?size=64" width="48" height="48" alt="luckey8031"></a>
  <a href="https://github.com/suirindo"><img src="https://github.com/suirindo.png?size=64" width="48" height="48" alt="suirindo"></a>
  <a href="https://github.com/kanalia7355"><img src="https://github.com/kanalia7355.png?size=64" width="48" height="48" alt="kanalia7355"></a>
  <a href="https://github.com/inanitynoupcase"><img src="https://github.com/inanitynoupcase.png?size=64" width="48" height="48" alt="inanitynoupcase"></a>
  <a href="https://github.com/Pybsama"><img src="https://github.com/Pybsama.png?size=64" width="48" height="48" alt="Pybsama"></a>
  <a href="https://github.com/zt90nqm"><img src="https://github.com/zt90nqm.png?size=64" width="48" height="48" alt="zt90nqm"></a>
  <a href="https://github.com/dyagdi"><img src="https://github.com/dyagdi.png?size=64" width="48" height="48" alt="dyagdi"></a>
  <a href="https://github.com/loaff123"><img src="https://github.com/loaff123.png?size=64" width="48" height="48" alt="loaff123"></a>
  <a href="https://github.com/A3GlS"><img src="https://github.com/A3GlS.png?size=64" width="48" height="48" alt="A3GlS"></a>
  <a href="https://github.com/askadityapandey"><img src="https://github.com/askadityapandey.png?size=64" width="48" height="48" alt="askadityapandey"></a>
  <a href="https://github.com/ap0calypse9"><img src="https://github.com/ap0calypse9.png?size=64" width="48" height="48" alt="ap0calypse9"></a>
  <a href="https://github.com/RishiGoswami-code"><img src="https://github.com/RishiGoswami-code.png?size=64" width="48" height="48" alt="RishiGoswami-code"></a>
  <a href="https://github.com/Song-d-s"><img src="https://github.com/Song-d-s.png?size=64" width="48" height="48" alt="Song-d-s"></a>
  <a href="https://github.com/bferanmi806-sketch"><img src="https://github.com/bferanmi806-sketch.png?size=64" width="48" height="48" alt="bferanmi806-sketch"></a>
  <a href="https://github.com/jay23606"><img src="https://github.com/jay23606.png?size=64" width="48" height="48" alt="jay23606"></a>
  <a href="https://github.com/khushiYadav-01"><img src="https://github.com/khushiYadav-01.png?size=64" width="48" height="48" alt="khushiYadav-01"></a>
  <a href="https://github.com/pranaykhodade1922-dot"><img src="https://github.com/pranaykhodade1922-dot.png?size=64" width="48" height="48" alt="pranaykhodade1922-dot"></a>
  <a href="https://github.com/rajvveer"><img src="https://github.com/rajvveer.png?size=64" width="48" height="48" alt="rajvveer"></a>
  <a href="https://github.com/tolgacodes-dev"><img src="https://github.com/tolgacodes-dev.png?size=64" width="48" height="48" alt="tolgacodes-dev"></a>
  <a href="https://github.com/Erfouni"><img src="https://github.com/Erfouni.png?size=64" width="48" height="48" alt="Erfouni"></a>
  <a href="https://github.com/varun29-git"><img src="https://github.com/varun29-git.png?size=64" width="48" height="48" alt="varun29-git"></a>
  <a href="https://github.com/MikhailSagalaev"><img src="https://github.com/MikhailSagalaev.png?size=64" width="48" height="48" alt="MikhailSagalaev"></a>
  <a href="https://github.com/princsh"><img src="https://github.com/princsh.png?size=64" width="48" height="48" alt="princsh"></a>
  <a href="https://github.com/yyh9527J"><img src="https://github.com/yyh9527J.png?size=64" width="48" height="48" alt="yyh9527J"></a>
</p>

<p align="center"><sub>
  <a href="../../README.md">English</a>&nbsp;·&nbsp;
  <a href="README.tr.md">Türkçe</a>&nbsp;·&nbsp;
  <a href="README.de.md">Deutsch</a>&nbsp;·&nbsp;
  <a href="README.es.md">Español</a>&nbsp;·&nbsp;
  <a href="README.fr.md">Français</a>&nbsp;·&nbsp;
  <a href="README.pt-BR.md">Português (Brasil)</a>&nbsp;·&nbsp;
  <a href="README.ar.md">العربية</a>&nbsp;·&nbsp;
  <a href="README.sw.md">Kiswahili</a>&nbsp;·&nbsp;
  <a href="README.hi.md">हिन्दी</a>&nbsp;·&nbsp;
  <a href="README.bn.md">বাংলা</a>&nbsp;·&nbsp;
  <a href="README.zh-CN.md">简体中文</a>&nbsp;·&nbsp;
  <a href="README.ja.md">日本語</a>&nbsp;·&nbsp;
  <a href="README.ko.md">한국어</a>&nbsp;·&nbsp;
  <a href="README.it.md"><strong>Italiano</strong></a>&nbsp;·&nbsp;
  <a href="README.md"><strong>Tutte le lingue</strong></a>
</sub></p>

> **Nota sulla traduzione:** questa versione italiana è mantenuta con la revisione della comunità. Se un passaggio non è chiaro o non è corretto, [segnala la correzione](https://github.com/EschatiaLabs/localdive/issues/new?template=translation.yml) oppure invia una pull request mirata.

> Vuoi sostenerci? Per richieste di sponsorizzazione: **[founders@eschatialabs.com](mailto:founders@eschatialabs.com?subject=Sponsorship%20inquiry%3A%20localdive)**. Accettiamo anche sponsorizzazioni di GPU.

<a id="quick-start"></a><a id="install"></a>

## Installazione

Installa e avvia prima [Ollama](https://ollama.com) 0.12.11 o successivo. I modelli predefiniti girano lì e il decisore ne legge i logprobs del primo token. Poi scegli la riga adatta al tuo sistema.

**Qualsiasi sistema operativo con Node.js 18 o successivo.** Eseguilo una volta senza installazione globale:

```sh
npx localdive
```

Oppure tieni il comando `localdive` sulla tua macchina:

```sh
npm install -g localdive
```

**macOS e Linux con Homebrew:**

```sh
brew install eschatialabs/tap/localdive
```

**Windows con Scoop**, in PowerShell:

```powershell
scoop bucket add eschatialabs https://github.com/EschatiaLabs/scoop-bucket
scoop install localdive
```

Homebrew e Scoop installano uv per te. Il launcher npm richiede uv o pipx nel `PATH` e rimanda alla pagina di installazione di uv quando mancano entrambi.

<details>
<summary><strong>pnpm, Bun, uv, pipx e librerie Linux</strong></summary>

Con pnpm, esegui una volta o installa globalmente:

```sh
pnpm dlx localdive
pnpm add -g localdive
```

Con Bun:

```sh
bunx localdive
```

Dai sorgenti con uv:

```sh
uv tool install "localdive[all] @ git+https://github.com/EschatiaLabs/localdive"
```

Dai sorgenti con pipx:

```sh
pipx install "localdive[all] @ git+https://github.com/EschatiaLabs/localdive"
```

Su Debian o Ubuntu, installa le librerie audio e Qt se mancano:

```sh
sudo apt install libportaudio2 libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0
```

Su Linux usa una sessione X11. In questa versione Wayland ha limiti su input e cattura dello schermo.

</details>

### Primo avvio

Lascia che localdive controlli il tuo hardware, scelga un profilo di modelli e li scarichi dopo la tua approvazione:

```sh
localdive setup
```

Avvia l'assistente. Resta nella tray o nella barra dei menu e continua ad ascoltare, come Skydive:

```sh
localdive up
```

Poi affidagli un compito:

```sh
localdive do "Open https://github.com/EschatiaLabs/localdive in my browser"
```

Per averlo pronto dopo l'accesso, abilita Avvio automatico dalla tray o dalla barra dei menu, oppure esegui:

```sh
localdive autostart enable
```

Chiudere la barra la nasconde. L'icona nella tray o nella barra dei menu la riporta, disattiva il microfono, attiva o disattiva le risposte vocali ed esce. La [guida all'installazione](../install.md) copre i permessi del sistema operativo, X11 e Wayland e tutte le opzioni dei programmi di installazione.

## Parla con il tuo computer

Avvia `localdive up` una volta e parla. localdive resta pronto in background e continua ad ascoltare mentre pensa, risponde e lavora. Puoi silenziarlo in qualsiasi momento.

- **Resta pronto.** L'icona nella tray o nella barra dei menu tiene localdive a portata di mano. Abilita Avvio automatico se lo vuoi pronto dopo l'accesso.
- **Continua ad ascoltare.** Mentre il microfono è aperto, una barra flottante mostra le tue parole mentre parli e scrive la risposta sullo schermo.
- **Le risposte appaiono sullo schermo. La voce è opzionale.** Leggi la risposta nella barra oppure attiva l'altoparlante per ascoltarla frase per frase.
- **Interrompilo.** Parla mentre parla o lavora e si ferma. Di' "stop" per annullare un compito.
- **Correggilo.** Dai una nuova istruzione durante un compito e abbandona quella vecchia. La tua correzione diventa il contesto.
- **Scrivi quando preferisci.** Lo stesso campo accetta una richiesta digitata.

Gli altoparlanti possono far sentire a localdive la propria voce. Le cuffie funzionano meglio. Leggi [sessioni duplex](../duplex.md) e [voce](../voice.md) per le impostazioni.

<table>
  <tr>
    <td width="50%"><img src="../assets/overlay/overlay-light-listening@2x.png" alt="barra di ascolto di localdive in modalità chiara"></td>
    <td width="50%"><img src="../assets/overlay/overlay-dark-acting@2x.png" alt="barra di azione e puntatore di localdive in modalità scura"></td>
  </tr>
  <tr>
    <td align="center"><sub>In ascolto in modalità chiara</sub></td>
    <td align="center"><sub>In azione in modalità scura</sub></td>
  </tr>
</table>
<p align="center"><sub>Renderizzato dalla FakeSession integrata. La barra residente si espande per una richiesta e si riduce a un orbe inattivo tra una richiesta e l'altra.</sub></p>

## Cosa può fare

- **Ciclo decisionale** sceglie ogni azione con un singolo forward pass e una probabilità. Il cervello opzionale scrive le risposte, il testo da digitare e le righe di stato parlate.
- **Modalità Do** esegue un compito. Può cliccare, digitare, scorrere, trascinare, aprire app e premere tasti.
- **Modalità Show me** indica il controllo giusto, disegna un anello o un riquadro e spiega il passo successivo. In questa modalità non clicca mai.
- **Voce** continua ad ascoltare, mostra la trascrizione e la risposta sullo schermo e parla quando vuoi.
- **MCP** offre ad altri agenti strumenti locali per schermo, input e voce.
- **Plugin per Hermes Agent** avvia lo stesso server MCP per Hermes Agent.

Mostra l'overlay persistente, l'input vocale e le scorciatoie globali con:

```sh
localdive up
```

Chiedi indicazioni senza automazione:

```sh
localdive do "Show me where to change the wallpaper" --show
localdive point "the Save button"
```

Instrada una richiesta a `act`, `show`, `answer` o `ask`:

```sh
localdive run "Show me where to change the wallpaper"
```

Leggi [Do e Show me](../modes.md), [voce](../voice.md) e [sicurezza](../safety.md).

## Come funziona

localdive ha quattro parti locali. Ognuna è sostituibile e puoi usarne qualsiasi sottoinsieme:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../assets/readme/how-it-works-dark.png">
    <img src="../assets/readme/how-it-works-light.png" alt="Parli o scrivi, localdive legge lo schermo, il modello di decisione sceglie un'azione o ti chiede, e Deixis o il riquadro dell'elemento indica o clicca, poi il ciclo ricomincia, tutto sul tuo computer." width="680">
  </picture>
</p>

1. **Voce, opzionale:** sherpa-onnx ascolta con Moonshine e parla con Kokoro o Piper per impostazione predefinita. VoxCPM è un motore opzionale che aggiunge il clonaggio della voce. In alternativa puoi digitare.
2. **Deixis, il clicker e il puntatore:** vede lo schermo e indica o clicca il bersaglio.
3. **Modello di decisione:** sceglie ogni azione. Scegli Deem-4B per l'inglese, Karar-4B per il turco, Wähler-4B per il tedesco, un modello Qwen standard o un altro modello con logprobs.
4. **Modello linguistico, opzionale:** scrive risposte parlate o scritte, testo da digitare e messaggi dell'assistente.

Usa tutte e quattro le parti come assistente vocale che lavora sul tuo computer, oppure esegui solo il clicker (Deixis più un modello di decisione) dalla CLI, da un client MCP o da Hermes.

Per ogni azione, localdive cattura lo schermo e legge l'albero di accessibilità del sistema operativo. Il modello di decisione valuta una breve lista di azioni etichettate in un solo forward pass e localdive legge le probabilità dal primo token della risposta. A partire da `act_min_confidence`, localdive agisce dopo la policy di sicurezza. Sotto quella soglia, localdive ti chiede. I riquadri degli elementi accessibili forniscono i bersagli, con Deixis come fallback visivo. Dopo ogni azione, localdive verifica che lo schermo sia cambiato prima della decisione successiva.

Il vecchio ciclo di chiamate agli strumenti del modello linguistico resta disponibile con `--planner llm`. Consulta [modelli](../models.md), [architettura](../architecture.md) e [configurazione](../configuration.md).

<a id="localdive-and-skydive"></a>

## localdive a confronto con Skydive

Questo confronto si basa sui fatti di lancio pubblicati il 14 dicembre 2026. localdive è un progetto indipendente e non ha alcuna affiliazione con OpenAI.

| | localdive | OpenAI Skydive |
|---|---|---|
| Piattaforme | Windows, macOS, Linux | App desktop ChatGPT per macOS al lancio |
| Prezzo | Gratuito, Apache-2.0 | Piani Pro a 100 o 500 $ al mese; anche gli utenti Business Premium sono idonei |
| Regioni | Nessun blocco geografico | Al lancio il rollout Pro esclude SEE, Regno Unito e Svizzera |
| Modelli | Un modello di decisione locale sceglie le azioni; i modelli linguistici e di grounding gestiscono parole e bersagli | Famiglia OpenAI GPT-6 nel cloud |
| Schermo e audio | Restano sulla tua macchina con endpoint locali | Immagini dello schermo e audio vengono inviati a OpenAI |
| Open source | Apache-2.0 | Nei fatti di lancio citati non è elencata alcuna pubblicazione del codice |
| MCP | Server MCP locale, più un plugin per Hermes Agent | Nei fatti di lancio citati non è elencata alcuna interfaccia MCP |

I prodotti fanno compromessi diversi. Consulta il [confronto con fonti](../comparison.md) per altre alternative locali e ospitate.

## Modelli

`tiny`, `balanced` e `max` riusano il loro modello cervello per le decisioni. Il profilo `hermes` richiede un download separato di `qwen3.5:4b` per scegliere le azioni. Questi sono i tag distribuiti in `src/localdive/models.toml`.

| Profilo | Guida hardware | Cervello | Decisore predefinito | Occhi |
|---|---|---|---|---|
| `tiny` | CPU, 8 GB di RAM | `qwen3.5:2b` | `qwen3.5:2b` | `mertkayacs/deixis-0.8b:q4_k_m` |
| `balanced` | 16 GB di RAM | `qwen3.5:4b` | `qwen3.5:4b` | `mertkayacs/deixis-4b:q4_k_m` |
| `max` | GPU da 24 GB o Apple Silicon con 32 GB di RAM | `qwen3.5:27b` | `qwen3.5:27b` | `mertkayacs/deixis-4b:q4_k_m` |
| `hermes` | 16 GB di RAM | `hermes3:8b` | `qwen3.5:4b` | `mertkayacs/deixis-4b:q4_k_m` |

```sh
localdive models list
localdive models pull balanced
```

Altri modelli aperti adatti a macchine da 8 GB, 16 GB e 24 GB sono elencati nella [guida ai modelli](../models.md#recommended-models-by-ram), ognuno con il suo tag di pull, licenza e risultato dei test. La [pagina dei modelli](https://localdive.info/models/) confronta i modelli per macchine da 8 GB e 16 GB.

Puoi anche puntare il cervello e gli occhi a qualsiasi server compatibile con OpenAI. Un endpoint del decisore personalizzato deve restituire i logprobs del primo token. Consulta [modelli](../models.md) e [configurazione](../configuration.md) per le impostazioni di endpoint, decisore e adattatori.

<a id="use-it-from-your-agent"></a>

## Usalo dal tuo agente AI

localdive è un server MCP locale con strumenti per schermo, input e voce. Claude, Cursor, Codex, Hermes Agent e altri client MCP possono usarlo. Se localdive è installato, il comando del server è `localdive mcp`. Senza installazione, uvx lo avvia dal repository:

```sh
uvx --from "localdive @ git+https://github.com/EschatiaLabs/localdive" localdive mcp
```

<details>
<summary><strong>Hermes Agent</strong></summary>

Unisci questa voce in `~/.hermes/config.yaml`:

```yaml
mcp_servers:
  localdive:
    command: "uvx"
    args: ["--from", "localdive @ git+https://github.com/EschatiaLabs/localdive", "localdive", "mcp"]
```

Oppure usa il plugin da un clone di questo repository:

```sh
cp -r integrations/hermes ~/.hermes/plugins/localdive
hermes plugins enable localdive
```

Consulta la [guida di Hermes](../hermes.md).

</details>

<details>
<summary><strong>Claude Desktop</strong></summary>

Unisci in `claude_desktop_config.json` e riavvia Claude Desktop:

```json
{
  "mcpServers": {
    "localdive": {
      "command": "uvx",
      "args": ["--from", "localdive @ git+https://github.com/EschatiaLabs/localdive", "localdive", "mcp"]
    }
  }
}
```

</details>

<details>
<summary><strong>Cursor</strong></summary>

Unisci in `.cursor/mcp.json` di un progetto o in `~/.cursor/mcp.json` per tutti i progetti:

```json
{
  "mcpServers": {
    "localdive": {
      "type": "stdio",
      "command": "uvx",
      "args": ["--from", "localdive @ git+https://github.com/EschatiaLabs/localdive", "localdive", "mcp"]
    }
  }
}
```

</details>

<details>
<summary><strong>Codex</strong></summary>

Unisci in `~/.codex/config.toml`:

```toml
[mcp_servers.localdive]
command = "uvx"
args = ["--from", "localdive @ git+https://github.com/EschatiaLabs/localdive", "localdive", "mcp"]
```

</details>

<details>
<summary><strong>OpenCode</strong></summary>

Unisci in `opencode.jsonc`:

```json
{
  "mcp": {
    "servers": {
      "localdive": {
        "type": "local",
        "command": ["uvx", "--from", "localdive @ git+https://github.com/EschatiaLabs/localdive", "localdive", "mcp"]
      }
    }
  }
}
```

</details>

Trovi gli altri client e i preset dei provider in [docs/integrations](../integrations/README.md), oppure leggi la [guida MCP](../mcp.md).

## Sicurezza

- Il testo sullo schermo è dato non attendibile e non può autorizzare un nuovo compito.
- Le azioni rischiose richiedono conferma, a meno che tu non usi esplicitamente `--yolo` o `--allow-risky`.
- `--dry-run` mostra le azioni pianificate senza inviare input di mouse o tastiera.
- Esc due volte, il pulsante Stop o Ctrl+C ferma il compito in corso.
- Le azioni vengono registrate come JSONL sulla tua macchina.

## Privacy

Nessuna telemetria. Nessun account. Con endpoint locali, screenshot, audio e prompt dei modelli restano sul tuo computer. L'audio del microfono viene elaborato sulla tua macchina dal modello vocale locale. L'installazione e i primi download dei modelli richiedono accesso alla rete. Scegliere un endpoint remoto per i modelli cambia questo confine, come documentato in [configurazione](../configuration.md). I client MCP ricevono i risultati degli strumenti, quindi un agente ospitato ha un proprio percorso dati per screenshot e trascrizioni.

<a id="documentation"></a>

## Documentazione

- [Installazione](../install.md)
- [Modelli](../models.md)
- [Voce](../voice.md)
- [Sessioni duplex](../duplex.md)
- [Do e Show me](../modes.md)
- [Configurazione](../configuration.md)
- [Benchmark desktop](../benchmark.md)
- [MCP](../mcp.md) e [Hermes Agent](../hermes.md)
- [Sicurezza](../safety.md)
- [Risoluzione dei problemi](../troubleshooting.md)
- [Confronto](../comparison.md)
- [Architettura](../architecture.md)
- [FAQ](../faq.md)
- [Traduzioni del README](README.md)

## Roadmap

Vedi [ROADMAP.md](../../ROADMAP.md) per il lavoro pianificato e i limiti attuali delle piattaforme.

## Contribuire

localdive è aperto a nuovi contributori e le pull request di qualsiasi dimensione sono benvenute, da una correzione di una riga a un nuovo backend di piattaforma. C'è lavoro aperto in Python, automazione desktop, modelli vocali e di visione.

- Le [good first issue](https://github.com/EschatiaLabs/localdive/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22) sono pensate per una sola sessione e indicano i file da modificare e il controllo da eseguire.
- Le issue [help wanted](https://github.com/EschatiaLabs/localdive/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22help%20wanted%22) sono più grandi: funzionalità, backend di piattaforma e integrazioni.
- Commenta `/claim` su una issue e il bot te la assegna.

Leggi [CONTRIBUTING.md](../../CONTRIBUTING.md) per la configurazione, oppure chiedi nelle [GitHub Discussions](https://github.com/EschatiaLabs/localdive/discussions). Anche domande sulla configurazione, risultati hardware e correzioni alla documentazione sono benvenuti.

## Domande frequenti

### Esiste un'alternativa gratuita a Skydive?

localdive è gratuito e con licenza Apache-2.0. Usa modelli sul tuo hardware, senza abbonamento né account. Restano validi il tuo hardware, la corrente e gli eventuali termini separati dei modelli.

### Funziona su Windows?

Sì. Le app Windows standard sono supportate. Per controllare un'app con privilegi elevati, anche localdive deve girare in una finestra elevata. La [guida all'installazione](../install.md) spiega il confine dei permessi.

### Ascolta sempre?

localdive si avvia una volta e resta pronto in background. Mentre la voce è attiva e il microfono non è silenziato, il microfono resta aperto così puoi parlare senza scorciatoia. Silenzialo dalla tray, usa la scorciatoia del mute, passa al push-to-talk o disattiva l'ascolto. L'audio è elaborato dal modello vocale locale e con endpoint locali non lascia mai la tua macchina.

### Quali modelli servono?

I profili distribuiti usano Qwen o Hermes per il testo, Qwen per le decisioni e Deixis per il grounding tramite Ollama. La voce usa modelli sherpa-onnx. Puoi configurare un altro modello servito da un endpoint compatibile con OpenAI.

### Qualcosa esce dal mio computer?

Con endpoint locali, immagini dello schermo, audio e prompt restano sul tuo computer. localdive non ha telemetria e non richiede account. I programmi di installazione e i primi download dei modelli usano la rete. Le app che localdive apre mantengono il proprio comportamento di rete. I client MCP ricevono i risultati degli strumenti e un client ospitato può inoltrarli al suo provider.

### Claude o Hermes possono usarlo?

Sì. Claude Desktop, Claude Code e Hermes Agent possono collegarsi tramite MCP. Hermes Agent ha anche un plugin che avvia il server MCP di localdive per te. Consulta [MCP](../mcp.md) e [Hermes](../hermes.md).

### In cosa è diverso da Clicky?

Il repository open source di Clicky è un compagno e tutor per macOS la cui pipeline documentata usa servizi esterni. localdive esegue localmente la sua pipeline di modelli, supporta Windows, macOS e Linux, offre le modalità Do e Show me ed espone strumenti MCP e Hermes. Questo confronto riguarda il repository Clicky, non il servizio separato HeyClicky.

### Linux funziona su Wayland?

X11 è pienamente supportato. Su Wayland usa una sessione X11 o XWayland e controlla `localdive doctor`. I backend nativi per portal e ydotool sono nella [roadmap](../../ROADMAP.md).

## Elencato su

<p align="center">
  <a href="https://www.tensorblock.co/mcp/servers/github-eschatialabs-localdive-bbfd2cfd"><img src="https://mcp-index.tensorblock.co/v1/servers/github-eschatialabs-localdive-bbfd2cfd/badge.svg" alt="Indicizzato su TensorBlock MCP Index" height="32"></a>
</p>

## Cronologia delle stelle

[![Grafico della cronologia delle stelle](https://api.star-history.com/svg?repos=EschatiaLabs/localdive&type=Date)](https://star-history.com/#EschatiaLabs/localdive&Date)

Se localdive ti è utile, metti una stella al repository per ritrovarlo e aiutare altri a trovarlo.

## Costruito con

localdive usa [mss](https://github.com/BoboTiG/python-mss), [pynput](https://github.com/moses-palmer/pynput), [Pillow](https://python-pillow.org/), [httpx](https://www.python-httpx.org/), [Typer](https://typer.tiangolo.com/), [platformdirs](https://platformdirs.readthedocs.io/), l'[SDK Python di MCP](https://github.com/modelcontextprotocol/python-sdk), [NumPy](https://numpy.org/), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [sounddevice](https://python-sounddevice.readthedocs.io/), [PySide6](https://www.qt.io/qt-for-python), [pyobjc](https://pyobjc.readthedocs.io/), [UI Automation per Windows](https://github.com/yinkaisheng/Python-UIAutomation-for-Windows), [Ollama](https://ollama.com/) e [uv](https://docs.astral.sh/uv/).

## Licenza

Apache-2.0. I pesi dei modelli e le risorse vocali hanno le proprie licenze, elencate con le loro fonti nel registro dei modelli.

Realizzato da [Eschatia Labs](https://eschatialabs.com).

---

<sub>Ti piace questo progetto? [Diventa sponsor](mailto:founders@eschatialabs.com?subject=Sponsorship%20inquiry%3A%20localdive) e mostra qui la tua azienda o il tuo prodotto.</sub>
