let wrap=document.querySelector('.wrap');
console.log(wrap);

//1.创建一个新节点
let newP=document.createElement('p');

//2.添加节点   元素.appendChild(新节点)
wrap.appendChild(newP);

//3.在你创建节点 添加文本
// let text=document.createTextNode('明天去钓鱼');
// newP.appendChild(text);

newP.innerHTML='大家看到了吗? 我是新增节点内容123';


let link=document.createElement('a');
link.innerHTML='点击我就可以看到好看的';
wrap.appendChild(link);




