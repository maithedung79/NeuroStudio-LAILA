import {t, getLanguage} from './i18n';
import React,{useState,useEffect,useRef,memo} from 'react';
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  applyNodeChanges,
  type Connection,
  type Edge,
  type EdgeChange,
  type Node,
  type NodeChange,
  type ReactFlowInstance,
} from '@xyflow/react';
import {ParameterFields} from './ParameterFields';
import {computeShapeFixes, applyShapeFixes} from './graphAutoFix';
import {Box,Plus,Search,Settings2,Copy,Wand2} from 'lucide-react';
import type {
  BlockSpec,
  Graph,
  GraphEdge,
  GraphKind,
  GraphNode,
  ParamValue,
  Project,
  ValidationResult,
} from './types';

type EditorFlowNode=Node<{label:React.ReactNode}>;
type NodePositionSnapshot={id:string;position:{x:number;y:number}};
interface GraphEditorProps{
  draft:Project;
  edit:(fn:(project:Project)=>void)=>void;
  registry:BlockSpec[];
  validation:ValidationResult|null;
}

const clone=<T,>(x:T):T=>structuredClone(x);
function GraphEditor({draft,edit,registry,validation}:GraphEditorProps){
 const [kind,setKind]=useState<GraphKind>('model'),[selected,setSelected]=useState<string|null>(null),[selectedIds,setSelectedIds]=useState<string[]>([]),[collapsed,setCollapsed]=useState<string[]>([]),[search,setSearch]=useState(''),[category,setCategory]=useState('all');
 const clipboard=useRef<{nodes:GraphNode[];edges:GraphEdge[]}|null>(null),flowInstance=useRef<ReactFlowInstance<EditorFlowNode,Edge>|null>(null),dragging=useRef(false);
 const [selectedEdges,setSelectedEdges]=useState<string[]>([]);
 const [flowNodes,setFlowNodes]=useState<EditorFlowNode[]>([]);
 const graph=draft.graphs.find((g)=>g.kind===kind)??draft.graphs[0],node=graph.nodes.find((n)=>n.id===selected);
 const available=registry.filter((r)=>r.kind===kind&&(kind!=='model'||(r.backend===draft.backend&&(!r.task||r.task===draft.task))));
 const categories=[...new Set(available.map((r)=>r.category||'Other'))];
 const list=available.filter((r)=>(category==='all'||(r.category||'Other')===category)&&[r.type,r.description,r.category||''].some(v=>v.toLowerCase().includes(search.toLowerCase())));

 const spec=registry.find((r)=>r.type===node?.type);
 const change=(fn:(g:Graph)=>void)=>edit((p)=>{const targetGraph=p.graphs.find((g)=>g.kind===kind);if(targetGraph)fn(targetGraph)});
 const hidden=new Set<string>();const leaders:Record<string,string>={};
 for(const n of graph.nodes){const group=n.position.group;if(group&&collapsed.includes(group)){if(!leaders[group])leaders[group]=n.id;else hidden.add(n.id)}}
 const buildNodes=():EditorFlowNode[]=>graph.nodes.filter((n)=>!hidden.has(n.id)).map((n)=>{const nodeErrors=(validation?.errors||[]).filter((e)=>e.node_id===n.id&&e.graph===kind);const isInvalid=nodeErrors.length>0;return {id:n.id,position:{x:n.position.x||0,y:n.position.y||0},type:n.type==='Input'||n.type==='Dataset'||n.type==='Train'?'input':n.type==='Output'||n.type==='Export'?'output':'default',selected:selectedIds.includes(n.id),data:{label:<div className="flow-label"><span className="node-type">{isInvalid&&<strong aria-label={t('Có lỗi')}>! </strong>}{n.position.group&&collapsed.includes(n.position.group)?'▣ Group · '+n.type:n.type}</span><small>{kind==='model'&&validation?.inferred?.[n.id]?JSON.stringify(validation.inferred[n.id].shape):n.id}</small></div>},className:isInvalid?'invalid-node':''}});
 const flowEdges:Edge[]=graph.edges.map((e,i)=>({id:'e'+i,selected:selectedEdges.includes('e'+i),interactionWidth:24,source:e.source,target:e.target,label:kind==='model'&&validation?.inferred?.[e.source]?JSON.stringify(validation.inferred[e.source].shape):'',style:{stroke:'var(--accent)',strokeWidth:1.6}})).filter((e)=>!hidden.has(e.source)&&!hidden.has(e.target));
 useEffect(()=>{if(!dragging.current)setFlowNodes(buildNodes())},[graph,validation,collapsed,selectedIds]);
 const commitPositions=(nodes:NodePositionSnapshot[])=>{
  const moved=nodes.filter(n=>{const original=graph.nodes.find((v)=>v.id===n.id);return original&&(original.position.x!==n.position.x||original.position.y!==n.position.y)});
  if(moved.length)change(g=>{for(const n of moved){const saved=g.nodes.find((v)=>v.id===n.id);if(saved)saved.position={...saved.position,...n.position}}});
 };
 const onChange=(changes:NodeChange<EditorFlowNode>[])=>{
  setFlowNodes(nodes=>applyNodeChanges(changes,nodes));
  const selections=changes.filter((c):c is Extract<NodeChange<EditorFlowNode>,{type:'select'}>=>c.type==='select');
  if(selections.length)setSelectedIds(ids=>{const next=new Set(ids);for(const c of selections){if(c.selected){next.add(c.id);setSelected(c.id)}else next.delete(c.id)}return [...next]});
  const removals=changes.filter((c):c is Extract<NodeChange<EditorFlowNode>,{type:'remove'}>=>c.type==='remove');
  if(removals.length)change(g=>{for(const c of removals){g.nodes=g.nodes.filter((n)=>n.id!==c.id);g.edges=g.edges.filter((e)=>e.source!==c.id&&e.target!==c.id)}});
  const keyboardMoves:NodePositionSnapshot[]=[];
  for(const c of changes){
   if(c.type==='position'&&c.position&&c.dragging===undefined)keyboardMoves.push({id:c.id,position:c.position});
  }
  if(!dragging.current&&keyboardMoves.length)commitPositions(keyboardMoves);
 };
 useEffect(()=>{const focus=(event:Event)=>{const detail=(event as CustomEvent<{kind:GraphKind;id:string}>).detail;if(!['data','model','experiment'].includes(detail.kind))return;setKind(detail.kind);setSelected(detail.id);setSelectedIds([detail.id]);setCollapsed([]);setTimeout(()=>flowInstance.current?.fitView({nodes:[{id:detail.id}],duration:250,padding:.5}),80)};window.addEventListener('neuro-focus-node',focus);return()=>window.removeEventListener('neuro-focus-node',focus)},[]);
 function copySelection(){const ids=selectedIds.length?selectedIds:selected?[selected]:[];clipboard.current={nodes:clone(graph.nodes.filter((n)=>ids.includes(n.id))),edges:clone(graph.edges.filter((e)=>ids.includes(e.source)&&ids.includes(e.target)))}}
 function pasteSelection(){if(!clipboard.current?.nodes.length)return;const c=clone(clipboard.current),idMap:Record<string,string>={};for(const n of c.nodes){idMap[n.id]='n'+crypto.randomUUID().replace(/-/g,'').slice(0,10)}change(g=>{for(const n of c.nodes){n.id=idMap[n.id];n.position={x:n.position.x+40,y:n.position.y+70};g.nodes.push(n)}for(const e of c.edges)g.edges.push({...e,source:idMap[e.source],target:idMap[e.target]})});setSelectedIds(Object.values(idMap))}
 useEffect(()=>{const key=(e:KeyboardEvent)=>{if(!(e.ctrlKey||e.metaKey)||['INPUT','TEXTAREA','SELECT'].includes((e.target as HTMLElement)?.tagName))return;if(e.key==='c'){e.preventDefault();copySelection()}if(e.key==='v'){e.preventDefault();pasteSelection()}};window.addEventListener('keydown',key);return()=>window.removeEventListener('keydown',key)},[graph,selectedIds,selected]);
 const outputDim=draft.task==='regression'?1:draft.classes;
 function add(r:BlockSpec,position?:{x:number;y:number},connectFrom?:string){if(kind==='model'&&draft.backend==='sklearn'){change(g=>{const original=g.nodes[0];g.nodes=[{id:original?.id||'estimator',position:original?.position||{x:100,y:100},type:r.type,version:1,params:Object.fromEntries(Object.entries(r.params).map(([k,v])=>[k,clone(v.default)]))}];g.edges=[]});setSelected(graph.nodes[0]?.id||'estimator');return}const id='n'+crypto.randomUUID().replace(/-/g,'').slice(0,10);change(g=>{g.nodes.push({id,type:r.type,version:1,params:Object.fromEntries(Object.entries(r.params).map(([k,v])=>[k,clone(v.default)])),position:position||{x:100+g.nodes.length*180,y:100}});if(connectFrom){const added=g.nodes[g.nodes.length-1],shape=validation?.inferred?.[connectFrom]?.shape,lastDim=typeof shape?.at(-1)==='number'?Number(shape.at(-1)):undefined;if(r.type==='Linear'&&lastDim!==undefined){added.params.in_features=lastDim;added.params.out_features=outputDim}if(r.type.startsWith('Conv')&&shape&&typeof shape[1]==='number')added.params.in_channels=shape[1];if((r.type.startsWith('BatchNorm')||r.type.startsWith('InstanceNorm'))&&shape&&typeof shape[1]==='number')added.params.num_features=shape[1];if(r.type==='GroupNorm'&&shape&&typeof shape[1]==='number')added.params.num_channels=shape[1];if(['RNN','GRU','LSTM'].includes(r.type)&&lastDim!==undefined)added.params.input_size=lastDim;if(r.type==='SelfAttention'&&lastDim!==undefined){added.params.embed_dim=lastDim;added.params.num_heads=[4,2,1].find(h=>lastDim%h===0)??1}if(r.type==='TransformerEncoderLayer'&&lastDim!==undefined){added.params.d_model=lastDim;added.params.nhead=[4,2,1].find(h=>lastDim%h===0)??1}if(['LayerNorm','RMSNorm'].includes(r.type)&&shape&&shape.length>=2&&lastDim!==undefined)added.params.normalized_shape=[lastDim];g.edges.push({source:connectFrom,target:id,source_port:'out',target_port:'in',order:0})}});setSelected(id)}
 const inputMode=draft.backend==='sklearn'?'tabular':(['image','tabular','sequence_cl','sequence_lf'].includes(draft.data?.input_mode)?draft.data.input_mode:'image');
 const nextForInput=inputMode==='tabular'?'Linear':inputMode==='sequence_cl'?'Conv1D':inputMode==='sequence_lf'?'GRU':'Conv2D';
 const nextForRecurrent=(node?.params?.output_mode==='last')?'Linear':'ReduceMean';
 const recommendationMap:Record<string,string>={Input:nextForInput,Conv2D:'BatchNorm2D',BatchNorm2D:'ReLU',Conv1D:'ReLU',BatchNorm1D:'ReLU',ReLU:inputMode==='sequence_cl'?'MaxPool1D':inputMode==='tabular'?'Linear':'MaxPool2D',MaxPool1D:'AdaptiveAvgPool1D',AvgPool1D:'AdaptiveAvgPool1D',AdaptiveAvgPool1D:'Flatten',MaxPool2D:'Flatten',AdaptiveAvgPool2D:'Flatten',RNN:nextForRecurrent,GRU:nextForRecurrent,LSTM:nextForRecurrent,SelfAttention:'ReduceMean',TransformerEncoderLayer:'ReduceMean',ReduceMean:'Linear',ReduceSum:'Linear',ReduceMax:'Linear',Flatten:'Linear',Linear:node?.params.out_features===outputDim?'Output':'ReLU'};
 const recommendationType=node&&!graph.edges.some((e)=>e.source===node.id)?recommendationMap[node.type]:null;
 const recommendation=available.find((r)=>r.type===recommendationType);
 const removeEdges=(ids:string[])=>{const indices=new Set(ids.map(id=>Number(id.slice(1))));change(g=>{g.edges=g.edges.filter((_,i)=>!indices.has(i))});setSelectedEdges([])};
 const graphErrorCount=(k:string)=>(validation?.errors||[]).filter((e)=>e.graph===k).length;
 const shapeFixes=kind==='model'&&draft.backend==='torch'?computeShapeFixes(draft,validation):[];
 const en=getLanguage()==='en';
 const selectedNodeErrors=node?(validation?.errors||[]).filter((e)=>e.node_id===node.id&&e.graph===kind):[];
 return <section className="editor"><div className="editor-top"><div className="graph-tabs">{(['data','model','experiment'] as const).map(k=>{const errCount=graphErrorCount(k);return <button key={k} className={kind===k?'selected':''} onClick={()=>{setKind(k);setCategory('all');setSearch('');setSelected(null)}}>{k==='data'?'DataGraph':k==='model'?'ModelGraph':'ExperimentGraph'}{errCount>0&&<span className="pill amber" style={{marginLeft:6}}>{errCount}</span>}</button>})}</div><div className="row">{shapeFixes.length>0&&<button type="button" className="secondary" onClick={()=>edit((p)=>applyShapeFixes(p,shapeFixes))}><Wand2 size={14}/>{en?`Auto-fix shapes (${shapeFixes.length})`:`Tự động khớp shape (${shapeFixes.length})`}</button>}<button className="text-btn" onClick={copySelection} title="Ctrl+C">Copy</button><button className="text-btn" onClick={pasteSelection} title="Ctrl+V">Paste</button><button className="text-btn" disabled={selectedIds.length<2} onClick={()=>{const group='g'+Date.now();change(g=>{for(const n of g.nodes)if(selectedIds.includes(n.id))n.position.group=group})}}>Group</button><button className="text-btn" onClick={()=>{const groups=graph.nodes.filter((n)=>selectedIds.includes(n.id)).map((n)=>n.position.group).filter((g):g is string=>typeof g==='string'&&g.length>0);const unique=[...new Set(groups)];setCollapsed(prev=>unique.length?unique.every(g=>prev.includes(g))?prev.filter(g=>!unique.includes(g)):[...new Set([...prev,...unique])]:[])}}>Collapse / Expand</button><button className="text-btn" onClick={()=>change(g=>{g.nodes.forEach((n,i)=>{n.position={...n.position,x:i*210,y:120}})})}>Auto layout</button></div></div><div className="editor-body"><aside className="palette"><div className="search"><Search size={14}/><input aria-label={t("Tìm block…")} placeholder={t("Tìm block…")} value={search} onChange={e=>setSearch(e.target.value)}/></div><label className="palette-category"><span>{t('Nhóm block')}</span><select aria-label="Block category" value={category} onChange={e=>setCategory(e.target.value)}><option value="all">{t('Tất cả nhóm')}</option>{categories.map(c=><option key={c}>{c}</option>)}</select></label><small>{t("THÊM BLOCK")} ({list.length})</small>{list.map((r)=><button key={r.type} title={t(r.description)} draggable onDragStart={e=>{e.dataTransfer.setData('application/neuro-block',r.type);e.dataTransfer.effectAllowed='move'}} onClick={()=>add(r)}><Box className="block-icon" size={16} aria-hidden="true"/><span className="block-name">{r.type}</span><Plus className="block-add-icon" size={16} aria-hidden="true"/></button>)}</aside><div className="canvas" onDragOver={e=>{e.preventDefault();e.dataTransfer.dropEffect='move'}} onDrop={e=>{e.preventDefault();const type=e.dataTransfer.getData('application/neuro-block');const r=registry.find((x)=>x.type===type);if(r)add(r,flowInstance.current?.screenToFlowPosition({x:e.clientX,y:e.clientY}))}}><ReactFlow key={kind} onNodeDragStart={()=>{dragging.current=true}} onNodeDragStop={(_,dragNode,nodes)=>{dragging.current=false;commitPositions(nodes.length?nodes:[dragNode])}} onInit={instance=>{flowInstance.current=instance}} nodes={flowNodes} edges={flowEdges} onNodesChange={onChange} onNodeClick={(_,n)=>{setSelected(n.id);setSelectedEdges([])}} selectionOnDrag multiSelectionKeyCode="Shift" onEdgesChange={(changes:EdgeChange<Edge>[])=>{const selections=changes.filter((c):c is Extract<EdgeChange<Edge>,{type:'select'}>=>c.type==='select');if(selections.length)setSelectedEdges(ids=>{const next=new Set(ids);for(const c of selections){if(c.selected)next.add(c.id);else next.delete(c.id)}return [...next]})}} onEdgeClick={(_,edge)=>{setSelectedEdges([edge.id]);setSelectedIds([]);setSelected(null)}} onEdgesDelete={edges=>removeEdges(edges.map(e=>e.id))} onConnect={(c:Connection)=>change(g=>{const maxOrder=Math.max(-1,...g.edges.filter((e)=>e.target===c.target).map((e)=>Number(e.order??0)));g.edges.push({source:c.source,target:c.target,source_port:'out',target_port:'in',order:maxOrder+1})})} fitView elevateNodesOnSelect={false} minZoom={0.15} maxZoom={2} deleteKeyCode={["Delete","Backspace"]}><Background color="var(--canvas-dot)" gap={20}/><Controls/><MiniMap pannable zoomable nodeColor="var(--accent)"/></ReactFlow></div><aside className="inspector">{graph.edges.length>0&&<details className="connections-list" open={selectedEdges.length>0}><summary>{t('Kết nối')} ({graph.edges.length})</summary>{graph.edges.map((e,i)=><div className="row" key={i}><small>{e.source} → {e.target}</small><button className="text-btn danger" aria-label={t('Xóa kết nối')+' '+e.source+' to '+e.target} onClick={()=>removeEdges(['e'+i])}>{t('Xóa')}</button></div>)}</details>}{recommendation&&node&&<div className="recommendations"><strong>{t('Gợi ý bước tiếp theo')}</strong><p>{recommendation.type}</p><button className="secondary" onClick={()=>add(recommendation,{x:(node.position.x||0)+210,y:node.position.y||100},node.id)}>{t('Thêm và kết nối')}</button></div>}{node&&spec?<><span className="eyebrow">BLOCK INSPECTOR</span><h3>{node.type}</h3>{selectedNodeErrors.length>0&&<div className="banner error" role="alert"><div>{selectedNodeErrors.map((e,idx)=><p key={idx}>{e.message}</p>)}</div></div>}<p>{t(spec.description)}</p>{node.type==='Input'&&<p className="fine">{t({image:'Chế độ ảnh: ["B", 3, H, W]',tabular:'Chế độ bảng: ["B", F]',sequence_cl:'Chế độ chuỗi Conv1D: ["B", C, L]',sequence_lf:'Chế độ chuỗi RNN/Transformer: ["B", L, F]'}[inputMode as 'image'|'tabular'|'sequence_cl'|'sequence_lf'])}</p>}{spec.documentation_url&&<p><a href={spec.documentation_url} target="_blank" rel="noreferrer">PyTorch documentation</a></p>}<code>{node.id} · v{node.version}</code><ParameterFields prefix={node.id+node.type} rules={spec.params} values={node.params} onChange={(key:string,value:ParamValue)=>change(g=>{const targetNode=g.nodes.find((n)=>n.id===node.id);if(targetNode)targetNode.params[key]=value})}/>{validation?.inferred?.[node.id]&&<div className="shape-info">OUTPUT SHAPE<pre>{JSON.stringify(validation.inferred[node.id].shape)}</pre></div>}<button className="secondary" onClick={()=>{const copy=clone(node);copy.id='n'+crypto.randomUUID().replace(/-/g,'').slice(0,10);copy.position.x+=50;copy.position.y+=100;change(g=>g.nodes.push(copy));setSelected(copy.id)}}><Copy size={13}/>{t("Nhân bản block")}</button><button className="text-btn danger" onClick={()=>{change(g=>{g.nodes=g.nodes.filter((n)=>n.id!==node.id);g.edges=g.edges.filter((e)=>e.source!==node.id&&e.target!==node.id)});setSelected(null)}}>{t("Xóa block")}</button></>:<><Settings2 size={24}/><h3>{t("Tìm hiểu từng lớp")}</h3><p>{t("Chọn một block để xem tham số, shape và cách hoạt động. Nối các cổng để xây graph.")}</p><small>{t("Delete: xóa · Kéo nền: di chuyển · Cuộn: zoom")}</small></>}</aside></div></section>
}

export default memo(GraphEditor);
