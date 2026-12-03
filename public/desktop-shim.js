/* Ingbord 桌面桥：把 window.clapboardDesktop 接到本机 /api/desktop/* 磁盘工程库。
   普通 script（非 module），ES5 写法，供 index.html 在 main.tsx 之前加载。 */
(function () {
  if (typeof window === 'undefined') return;
  if (window.clapboardDesktop) return;

  var BASE = '/api/desktop';

  function post(path, body) {
    return fetch(BASE + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {})
    }).then(function (r) {
      return r.json();
    });
  }

  function get(path) {
    return fetch(BASE + path).then(function (r) {
      return r.json();
    });
  }

  window.clapboardDesktop = {
    isDesktop: true,

    openExternal: function (url) {
      try {
        window.open(url, '_blank');
      } catch (e) {}
      return Promise.resolve({ ok: true });
    },

    saveProjectDialog: function (defaultName) {
      return post('/save-dialog', { defaultName: defaultName || 'project' });
    },

    openProjectDialog: function () {
      return post('/open-dialog', {});
    },

    writeProjectFile: function (filePath, content) {
      return post('/write', { filePath: filePath, content: content });
    },

    readProjectFile: function (filePath) {
      return get('/read?filePath=' + encodeURIComponent(filePath)).then(function (r) {
        return r.content;
      });
    },

    listLibrary: function () {
      return get('/list');
    },

    upsertLibrary: function (record) {
      return post('/upsert', record);
    },

    loadLibraryProject: function (id) {
      return get('/load?id=' + encodeURIComponent(id));
    },

    deleteLibraryProject: function (id) {
      return post('/delete', { id: id });
    }
  };
})();
