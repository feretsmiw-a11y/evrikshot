// Shared character-catalog metadata and category filtering.
import assert from 'node:assert/strict';
import {
  SKIN_LIST, SKIN_CATEGORIES, SKIN_CATEGORY_BY_ID, skinsInCategory,
} from '../src/skins.js';

const expectedNames = [
  'Classic', 'Military', 'Futuristic', 'Fantasy', 'Sport',
  'Streetwear', 'Robot', 'Animal', 'Elite', 'Original',
];
assert.deepEqual(SKIN_CATEGORIES.map((category) => category.name), expectedNames,
  'all ten requested character categories exist in the shared data');
assert.equal(Object.keys(SKIN_CATEGORY_BY_ID).length, 10, 'category IDs are unique');
assert.equal(new Set(SKIN_LIST.map((skin) => skin.id)).size, SKIN_LIST.length,
  'skin IDs are unique');
assert.ok(SKIN_LIST.every((skin) => SKIN_CATEGORY_BY_ID[skin.category]),
  'each character belongs to a declared category');
assert.ok(SKIN_CATEGORIES.every((category) => {
  const members = skinsInCategory(category.id);
  return members.length > 0 && members.every((skin) => skin.category === category.id);
}), 'every category can be browsed and returns only matching characters');
assert.deepEqual(skinsInCategory('all'), SKIN_LIST,
  'the all-categories view preserves the full character catalogue');
assert.deepEqual(skinsInCategory('not-a-category'), [],
  'an unknown category does not accidentally expose unrelated characters');

console.log('✓ character catalog: ten shared styles, complete assignments, and category filters pass');
