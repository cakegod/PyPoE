class ExporterResult(list):
    def add_result(
        self,
        text=None,
        out_file=None,
        wiki_page=None,
        wiki_message="",
        data_pages: list[str] | None = None,
        **extra,
    ):
        data = {
            "text": text,
            "out_file": out_file,
            "wiki_page": wiki_page,
            "wiki_message": wiki_message,
            "data_pages": data_pages,
        }
        data.update(extra)
        self.append(data)
