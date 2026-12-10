const test = require('node:test'); const assert = require('node:assert/strict'); const fs=require('node:fs');
test('жобаға қажетті файлдар бар',()=>{['server.js','public/index.html','public/styles.css','public/app.js'].forEach(f=>assert.equal(fs.existsSync(require('node:path').join(__dirname,'..',f)),true))});
test('интерфейс қазақ тілінде және диплом тақырыбы көрсетілген',()=>{const h=fs.readFileSync(require('node:path').join(__dirname,'../public/index.html'),'utf8');assert.match(h,/Генеративті модельдер/);assert.match(h,/Мүсілім Жансерік Мұратбекұлы/);assert.match(h,/Суретті жүктеңіз/)});
