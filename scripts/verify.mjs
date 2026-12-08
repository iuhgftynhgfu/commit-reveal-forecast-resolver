// Read state back from a deployed CommitRevealForecastResolver
// (Studio Next, chain 61997).
// Usage: node verify.mjs <contractAddress> round <roundId>
//        node verify.mjs <contractAddress> reputation <address>
import { createClient } from 'genlayer-js';
import { studioDevnet } from 'genlayer-js/chains';
import { http } from 'viem';

const [,, addr, kind, id] = process.argv;
if (!addr || !kind || !id) {
  console.error('usage: node verify.mjs <contractAddress> round|reputation <id>');
  process.exit(1);
}
const fn = kind === 'round' ? 'get_round' : 'get_reputation';
const client = createClient({ chain: studioDevnet, transport: http(studioDevnet.rpcUrls.default.http[0]) });
const result = await client.readContract({ address: addr, functionName: fn, args: [id] });
console.log(`${fn}(${id}) =>`, JSON.stringify(result, null, 2));
