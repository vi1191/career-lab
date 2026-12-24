// Запуск Koda CLI из приложения Koda Desktop (Electron) в нережимном режиме.
//
// Зачем обёртка: при ELECTRON_RUN_AS_NODE=1 process.defaultApp === undefined,
// и commander в koda.js режет argv на 1 вместо 2 — путь к скрипту становится
// «неизвестным аргументом». Выставление defaultApp=true это чинит.
//
// Пример вызова (из корня репозитория):
//   ELECTRON_RUN_AS_NODE=1 "<путь к Koda Desktop.exe>" tools/advisor_cli.mjs \
//     -m claude-opus-5.6 --output-format text -p "задача"
//
// Модель advisor (claude-opus-5.6, xhigh) описана в роли
// ~/.koda/agents/advisor.md; здесь она не нужна — модель задаётся флагом -m.
import path from 'path';
import { pathToFileURL } from 'url';

process.defaultApp = true;

const bundle = path.join(
  path.dirname(process.execPath),
  'resources', 'koda-cli', 'bundle', 'koda.js',
);
await import(pathToFileURL(bundle).href);
