
function toggleDark(){
    const root = document.documentElement;
    root.classList.toggle('dark');
    try {
        localStorage.setItem(
            'darkMode',
            root.classList.contains('dark') ? '1' : '0'
        );
    } catch(e){}
}

try {
    if(localStorage.getItem('darkMode') === '1'){
        document.documentElement.classList.add('dark');
    }
} catch(e){}

function searchNews(value){
    const query = value.toLowerCase();
    document.querySelectorAll('.card').forEach(card => {
        card.style.display =
            card.textContent.toLowerCase().includes(query)
            ? '' : 'none';
    });
}
