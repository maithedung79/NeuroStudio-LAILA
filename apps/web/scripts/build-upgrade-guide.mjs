// Keep bilingual instructions readable after shutting down the app.
import {writeFileSync} from 'node:fs';
import {upgradeGuide} from '../src/upgradeReceipt.ts';
writeFileSync(new URL('../../../src/neurostudio/static/upgrade-guide.txt', import.meta.url),
  upgradeGuide(false) + '\n\n----------------------------------------\n\n' + upgradeGuide(true), 'utf8');
