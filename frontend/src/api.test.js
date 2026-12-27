import test from 'node:test';
import assert from 'node:assert/strict';
import {mergeBalls,addChat} from './api.js';
test('merge orders deliveries by seq and deduplicates replay',()=>{
 const result=mergeBalls([{seq:2,commentary:'old'},{seq:1}], [{seq:3},{seq:2,commentary:'new'}]);
 assert.deepEqual(result.map(x=>x.seq),[3,2,1]);assert.equal(result[1].commentary,'new');
});
test('chat IDs deduplicate HTTP and WebSocket delivery',()=>{
 const m={id:'a',createdAt:'2026-01-01'};assert.deepEqual(addChat([m],m),[m]);assert.equal(addChat([m],{id:'b',createdAt:'2026-01-02'}).length,2);
});
