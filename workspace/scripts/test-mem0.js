#!/usr/bin/env node
/**
 * Mem0 Test Script
 * Test Mem0 API connection and basic operations
 */

const { MemoryClient } = require('mem0ai');

const API_KEY = process.env.MEM0_API_KEY || 'm0-375w8aNfFxRiycUWeQV4yay5lMxwoREcYCTAhRq4';

async function testMem0() {
  console.log('🧠 Testing Mem0 API...\n');

  try {
    const client = new MemoryClient({ apiKey: API_KEY });

    // Test 1: Add a memory
    console.log('Test 1: Adding memory...');
    const messages = [
      { role: 'user', content: 'My name is 鹏哥 and I prefer using GrokSearch for web searches' }
    ];
    await client.add(messages, { user_id: 'pengge' });
    console.log('✅ Memory added successfully\n');

    // Test 2: Search memories
    console.log('Test 2: Searching memories...');
    const memories = await client.search('search preferences', { user_id: 'pengge' });
    console.log('✅ Search results:', memories);

    console.log('\n🎉 Mem0 is working!');
  } catch (error) {
    console.error('❌ Error:', error.message);
    process.exit(1);
  }
}

testMem0();
