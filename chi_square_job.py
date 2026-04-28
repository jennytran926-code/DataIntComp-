from mrjob.job import MRJob
from mrjob.step import MRStep
from mrjob.protocol import RawValueProtocol
import json
import re
import heapq

class ChiSquareJob(MRJob):
    delim_pattern = re.compile(r'[\s\d()\[\]{}.!?,;:+=\-_"\'`~#@&*%€$§\\/]+')
    OUTPUT_PROTOCOL = RawValueProtocol # For appropriate printing

    '''
    Mapper init method for initialization of the state where stopwords.txt
    is preprocessed and formatted correctly.
    '''
    def mapper_init(self):
        with open("stopwords.txt", "r") as f:
            self.stopwords = frozenset(line.strip().lower() for line in f) #immuatble collections are better optimized

    '''
    Mapper method for tokenization of each line by using regex pattern defined
    in delim_pattern variable above. Tokens are split based on the regex pattern
    and only unique tokens are ensured to be counted, by using a set.
    
    Yields following values by using Dummy Key technique to force mapper output to
    a single reducer: 
    - total document number
    - count per category
    - count of terms in category
    - count of terms
    '''
    def mapper(self, _, line):
        line = line.strip()
        if not line:
            return
        
        review = json.loads(line)
        category = review.get('category')       
        review_text = review.get('reviewText')  
        
        if not category or not review_text:     
            return 
        
        tokens = self.delim_pattern.split(review_text.lower())
        stopwords = self.stopwords
        unique_tokens = set(t for t in tokens if len(t)>1 and t not in stopwords)

        yield ('__N__', None), 1       # total documents
        yield ('__CAT__', category), 1     # count per category

        for term in unique_tokens:
            yield ('__TERM_CAT__', term, category), 1   # term in category
            yield ('__TERM__', term), 1                 # total num of terms

    '''
    Combiner used to count values yielded by the mapper in the first step to offload
    the following reducer.
    '''
    def combiner_count(self, key, values):
        yield key, sum(values)
            
    '''
    Reducer that counts values based on the Dummy Key passed from the mapper in the 
    first step. This reducer yields the values towards the next reducer for mathematical
    computation.
    '''
    def reducer_count(self, key, values):
        total = sum(values)
        tag = key[0]

        if tag == '__N__':
            yield None, ('N', total)

        elif tag == '__CAT__':
            category = key[1]
            yield None, ('CAT', category, total)
        
        elif tag == '__TERM_CAT__':
            term, category = key[1], key[2]
            yield None, ('TERM_CAT', term, category, total)
        
        elif tag == '__TERM__':
            term = key[1]
            yield None, ('TERM', term, total)
    
    '''
    Reducer used for mathematical computation based on gotten values to produce 
    following values for calculation of Chi-Square:

    A - documents IN category c that CONTAIN term t 
    B - documents NOT IN category c that CONTAIN term t 
    C - documents IN category c that DO NOT CONTAIN term t 
    D - documents NOT IN category c that DO NOT CONTAIN term t 
    
    Formula for calculation:
        chi_square = (N * (A*D - B*C)**2) / ((A+B)*(A+C)*(B+D)*(C+D))
    ,where N has been previously counted by reducer, representing total number of 
    documents.

    '''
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
        
            B = term_total - A
            C = cat_total - A
            D = N - A - B - C
            
            denom = (A + B) * (A + C) * (B + D) * (C + D)
            if denom == 0:
                continue
            chi_square = (N * (A*D - B*C)**2) / denom

            yield category, (chi_square, term)

    '''
    Mapper for pushing the same category to the same reducer to be able to order
    chi-square values per category, and merge all terms appropriately.
    '''
    def mapper_order_merge(self, key, values):
        yield None, (key, values)
        
    '''
    Reducer that orders top 75 terms per category by using heap1.nlargest() for 
    efficient ordering with Big-O of O(n). Additionally, it merges the terms and 
    formats the output for appropriate printing in the output.txt.
    '''
    def reducer_order_merge(self, _, values):
        # values_mat = list(values)
        per_category = {}
        merged_terms = set() 
        

        for category, (chi_square, term) in values:
            per_category.setdefault(category, []).append((chi_square, term))

        for category in sorted(per_category.keys()):
            terms = per_category[category]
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

    '''
    The processing is organized into 3 different steps, where each MRStep receives
    the the above parts of the job. In first step initialization and counting takes
    place, in the second the mathematical calculation, and in the third, final, step 
    ordering, merging and formatting is done.
    '''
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


