if (api.tool !== 'allocation_snapshot') throw Error('Unsupported request');
return api.read('assets', {});
