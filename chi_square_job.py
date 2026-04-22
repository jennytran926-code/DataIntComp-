from mrjob.job import MRJob
from mrjob.step import MRStep
from mrjob.protocol import RawValueProtocol
import json
import re
import heapq

class ChiSquareJob(MRJob):
    delim_pattern = re.compile(r'[\s\d()\[\]{}.!?,;:+=\-_"\'`~#@&*%€$§\\/]+')
    OUTPUT_PROTOCOL = RawValueProtocol

    def mapper_init(self):
        self.stopwords = set()
        with open("stopwords.txt", "r") as f:
            for line in f:
                self.stopwords.add(line.strip().lower())

    def mapper(self, _, line):
        line = line.strip()
        if not line:
            return
        
        review = json.loads(line)
        category = review['category']

        tokens = self.delim_pattern.split(review['reviewText'])
        unique_tokens = set(t.lower() for t in tokens if len(t)>1 and t.lower() not in self.stopwords)

        yield ('__N__', None), 1       # total documents
        yield ('__CAT__', category), 1     # count per category

        for term in unique_tokens:
            yield ('__TERM_CAT__', term, category), 1   # term in category
            yield ('__TERM__', term), 1                 # total num of terms

    def combiner_count(self, key, values):
        yield key, sum(values)
            
    def reducer_count(self, key, values):
        total = sum(values)
        tag = key[0]

        if tag == '__N__':
            yield None, ('N', total)

        if tag == '__CAT__':
            category = key[1]
            yield None, ('CAT', category, total)
        
        if tag == '__TERM_CAT__':
            term, category = key[1], key[2]
            yield None, ('TERM_CAT', term, category, total)
        
        if tag == '__TERM__':
            term = key[1]
            yield None, ('TERM', term, total)
    
    def reducer_math(self, term, values):
        N = 0
        cat_totals = {}
        term_totals = {}
        term_cat = {}

        for record in values:
            tag = record[0]

            if tag == 'N':
                N = record[1]
            elif tag == 'CAT':
                cat_totals[record[1]] = record[2]
            elif tag == 'TERM_CAT':
                term_cat[record[1], record[2]] = record[3]
            elif tag == 'TERM':
                term_totals[record[1]] = record[2]


        for (term, category), A in term_cat.items():
            cat_total = cat_totals.get(category, 0)
            term_total = term_totals.get(term, 0)
        # A - documents IN category c that CONTAIN term t 
        # B - documents NOT IN category c that CONTAIN term t 
        # C - documents IN category c that DO NOT CONTAIN term t 
        # D - documents NOT IN category c that DO NOT CONTAIN term t 
        # N - total number of documents 
            B = term_total - A
            C = cat_total - A
            D = N - A - B - C
            if (A + B) == 0 or (A + C) == 0 or (B + D) == 0 or (C + D) == 0:
                continue
            chi_square = (N * (A*D - B*C)**2) / ((A+B)*(A+C)*(B+D)*(C+D))

            yield category, (chi_square, term)

    # for pushing the same category to the same reducer
    def mapper_order_merge(self, key, values):
        yield None, (key, values)
        
    
    def reducer_order_merge(self, _, values):
        values_mat = list(values)
        per_category = {}
        merged_terms = set() 
        

        for category, (chi_square, term) in values_mat:
            per_category.setdefault(category, []).append((chi_square, term))

        for category, terms in per_category.items():
            top75 = heapq.nlargest(75, terms, key=lambda x: x[0])
            parts = [] # only for printing
            for chi_squared, term in top75:
                merged_terms.add(term) 
                parts.append(f"{term}:{chi_squared}") # only for printing
                
            top75_str = " ".join(parts)
            line = f'{category} {top75_str}'
            yield None, line

        sorted_terms = sorted(merged_terms)
        sorted_terms_str = " ".join(sorted_terms)

        yield None, sorted_terms_str

        
    def steps(self):
        return [
            MRStep(
                mapper_init = self.mapper_init,
                mapper = self.mapper,
                combiner = self.combiner_count,
                reducer = self.reducer_count
            ),
            MRStep(
                reducer = self.reducer_math
            ),
            MRStep(
                mapper = self.mapper_order_merge,
                reducer = self.reducer_order_merge
            )
        ]


if __name__ == '__main__':
    ChiSquareJob.run()


