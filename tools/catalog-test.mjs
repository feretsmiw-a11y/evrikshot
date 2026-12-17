// Shared character-catalog metadata and category filtering.
import assert from 'node:assert/strict';
import {
  BATTLE_HERO, HERO, SKIN_LIST, SKIN_CATEGORIES, SKIN_CATEGORY_BY_ID,
  heroFramesForSkin, heroGridForSkin, skinsInCategory,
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
assert.ok(SKIN_LIST.every((skin) => {
  const frames = heroFramesForSkin(skin);
  return skin.sprite?.idle?.length === HERO.rows
    && skin.sprite.idle.every((row) => row.length === HERO.cols)
    && frames.length === 1 + BATTLE_HERO.walk.length
    && frames.slice(1).every((frame) => frame.length === HERO.rows
      && frame.every((row) => row.length === HERO.cols));
}), 'every character has its own 24×34 idle art and four walk frames');
assert.equal(new Set(SKIN_LIST.map((skin) => heroGridForSkin(skin).join(''))).size, SKIN_LIST.length,
  'all 16 characters have visually distinct idle sprite grids, not just palette variants');
assert.ok(SKIN_LIST.every((skin) => heroFramesForSkin(skin).flat().every((row) =>
  [...row].every((ch) => ch === '.' || Object.hasOwn(HERO.palette, ch)))),
'all custom sprite pixels use the shared palette');
assert.deepEqual(skinsInCategory('not-a-category'), [],
  'an unknown category does not accidentally expose unrelated characters');

console.log('✓ character catalog: ten shared styles, complete assignments, and category filters pass');
