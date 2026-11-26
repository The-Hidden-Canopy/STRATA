"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
let init, change, stored="invalid", started=0;
const select={value:"",addEventListener:(_,fn)=>{change=fn;}};
const dataset={};
const ctx=vm.createContext({
  document:{addEventListener:(_,fn)=>{init=fn;},getElementById:()=>select,documentElement:{dataset}},
  localStorage:{getItem:()=>stored,setItem:(_,v)=>{stored=v;}},
  window:{StrataUpdatePill:{start:()=>{started++;}}},
});
vm.runInContext(fs.readFileSync(path.join(__dirname,"../strata/frontend/project-chrome.js"),"utf8"),ctx);
init();
assert.equal(dataset.theme,"system");
assert.equal(started,1);
select.value="dark";change();assert.equal(dataset.theme,"dark");assert.equal(stored,"dark");
select.value="light";change();assert.equal(dataset.theme,"light");
select.value="invalid";change();assert.equal(dataset.theme,"system");
console.log("STRATA chrome preference passed");
