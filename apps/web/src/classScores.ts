type ClassScore = {precision:number;recall:number;'f1-score':number;support:number};
type Classification = {labels:string[];report?:Record<string,ClassScore|number>;confusion_matrix:number[][]};

// Older runs could store a summary instead of the class row when a label
// matched a reserved sklearn key. Recover those scores without retraining.
export function classScores(result:Classification):ClassScore[] {
  const matrix=result.confusion_matrix;
  return result.labels.map((label,i)=>{
    const stored=result.report?.[label];
    if(stored&&typeof stored==='object'&&!['macro avg','weighted avg','micro avg','samples avg'].includes(label)){
      return stored;
    }
    const hits=matrix[i][i];
    const support=matrix[i].reduce((total,n)=>total+n,0);
    const predicted=matrix.reduce((total,row)=>total+row[i],0);
    return {
      precision:predicted?hits/predicted:0,
      recall:support?hits/support:0,
      'f1-score':support+predicted?2*hits/(support+predicted):0,
      support,
    };
  });
}
