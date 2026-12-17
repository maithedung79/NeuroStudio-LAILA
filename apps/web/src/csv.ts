// RFC 4180 records. Keep physical line numbers even when a quoted value spans lines.
export type RecordLine = {line:number; cells:string[]};
export const maxBytes = 2 * 1024 * 1024;
export const maxRows = 2000;

export function readCsv(text:string) {
  text=text.replace(/^\uFEFF/,'');
  const rows:RecordLine[]=[];
  let cells:string[]=[], field='', quoted=false, closed=false, line=1, first=1;
  const finish=()=>{cells.push(field);field='';closed=false;if(cells.length>500)throw Error('COLUMNS')};
  for(let i=0;i<text.length;i++){
    const c=text[i];
    const newline=c==='\r'||c==='\n';
    if(quoted){
      if(c==='"'){
        if(text[i+1]==='"'){field+='"';i++}
        else {quoted=false;closed=true}
      }else{
        if(c==='\n'||(c==='\r'&&text[i+1]!=='\n'))line++;
        field+=c;
      }
    }else if(newline){
      if(c==='\r'&&text[i+1]==='\n')i++;
      finish();rows.push({line:first,cells});cells=[];first=++line;
      if(rows.length>maxRows+1)throw Error('ROWS');
    }else if(c===',')finish();
    else if(c==='"'&&!field&&!closed)quoted=true;
    else if(c==='"'||closed)throw Error('QUOTE '+line);
    else field+=c;
  }
  if(quoted)throw Error('QUOTE '+first);
  if(field||closed||cells.length){finish();rows.push({line:first,cells})}
  if(rows.length>maxRows+1)throw Error('ROWS');
  if(rows.length<2)throw Error('EMPTY');
  const headers=rows.shift()!.cells.map(s=>s.trim());
  if(headers.some(s=>!s)||new Set(headers).size!==headers.length)throw Error('HEADER');
  return {headers,rows};
}

export function csvCell(value:unknown){
  const raw=String(value??'');
  // Avoid evaluating labels and original user fields as spreadsheet formulas.
  const safe=typeof value==='string'&&/^\s*[=+@-]/.test(raw)&&!Number.isFinite(Number(raw))?"'"+raw:raw;
  return '"'+safe.replace(/"/g,'""')+'"';
}

export function predictionHeaders(fields:string[], source:string[]){
  // Compare the actual CSV cells. Formula escaping can make two names identical.
  const used=new Set(fields.map(csvCell));
  const originals=new Set(source.map(csvCell));
  return fields.concat(source.map(name=>{
    let candidate=name;
    if(used.has(csvCell(name))){
      let index=1;
      do {
        candidate=(index===1?'source_':'source_'+index+'_')+name;
        index++;
      } while(used.has(csvCell(candidate))||originals.has(csvCell(candidate)));
    }
    used.add(csvCell(candidate));
    return candidate;
  }));
}
