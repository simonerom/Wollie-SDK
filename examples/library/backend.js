const page = await api.read("books", {});
const books = [];
for (const item of page.items.slice(0, 5)) {
  const {value} = await api.read("books", {id: item.id});
  books.push({title: value.title.slice(0, 100), year: value.year, finished: value.finished});
}
if (api.tool === "unfinished") {
  const count = books.filter(book => !book.finished).length;
  return {notify: count > 0, value: count};
}
return {books};
